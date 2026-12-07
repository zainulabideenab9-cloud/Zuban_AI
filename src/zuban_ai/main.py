"""FastAPI entry point with secure Meta webhook and local commerce workflows."""
import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session

from zuban_ai.agents import run_specialist
from zuban_ai.commerce import extract_order_id, hash_sender
from zuban_ai.config import get_settings
from zuban_ai.dashboard import router as dashboard_router
from zuban_ai.database import database_is_ready, get_db_session
from zuban_ai.observability import TRACE_HEADER, JsonFormatter, get_trace_id, log_event
from zuban_ai.outbound import build_audio_payload
from zuban_ai.providers import (
    ASRProvider,
    FakeASR,
    FakeTTS,
    TTSProvider,
    UnavailableASR,
    UnavailableTTS,
)
from zuban_ai.rate_limit import InMemoryRateLimiter
from zuban_ai.router import classify_intent
from zuban_ai.schemas import WhatsAppWebhookPayload, WorkflowAgentResponse
from zuban_ai.sessions import InMemorySessionStore
from zuban_ai.webhook import parse_meta_events, valid_meta_signature

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.4.0")
app.include_router(dashboard_router)
session_store = InMemorySessionStore(settings.conversation_session_ttl_seconds)
logger = logging.getLogger("zuban_ai.requests")
if not logger.handlers:
    _json_handler = logging.StreamHandler()
    _json_handler.setFormatter(JsonFormatter())
    logger.addHandler(_json_handler)
logger.setLevel(get_settings().log_level.upper())
logger.propagate = False
_rate_limiter: InMemoryRateLimiter | None = None
_rate_limiter_limit: int | None = None


def _webhook_limiter() -> InMemoryRateLimiter:
    global _rate_limiter, _rate_limiter_limit
    limit = get_settings().webhook_rate_limit_per_minute
    if _rate_limiter is None or _rate_limiter_limit != limit:
        _rate_limiter = InMemoryRateLimiter(limit)
        _rate_limiter_limit = limit
    return _rate_limiter


@app.middleware("http")
async def request_trace_middleware(request: Request, call_next):
    """Propagate a safe trace ID and log metadata only, never request contents."""
    trace_id = get_trace_id(request.headers.get(TRACE_HEADER))
    request.state.trace_id = trace_id
    started = perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers[TRACE_HEADER] = trace_id
        return response
    finally:
        log_event(
            logger, logging.INFO, "http_request_complete",
            trace_id=trace_id, method=request.method, path=request.url.path,
            status_code=status_code, duration_ms=round((perf_counter() - started) * 1000, 2),
        )


def get_asr_provider() -> ASRProvider:
    """Select an offline fake or the safe unavailable adapter by environment."""
    return FakeASR() if get_settings().asr_provider.lower() == "fake" else UnavailableASR()


def get_tts_provider() -> TTSProvider:
    """Select an offline fake or unavailable adapter; neither performs network I/O."""
    return FakeTTS() if get_settings().tts_provider.lower() == "fake" else UnavailableTTS()


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "zuban-ai"}

@app.get("/health/live", tags=["system"])
async def health_live() -> dict[str, str]:
    return {"status": "live", "service": "zuban-ai"}


@app.get("/health/ready", tags=["system"])
async def health_ready() -> dict[str, object]:
    registry_path = Path(get_settings().model_registry_path)
    db_ok = database_is_ready()
    registry_ok = registry_path.is_file()
    ready = db_ok and registry_ok
    return {
        "status": "ready" if ready else "not_ready",
        "checks": {"database": db_ok, "model_registry": registry_ok},
    }


@app.get("/webhook/whatsapp", tags=["webhook"])
async def verify_whatsapp_webhook(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> Response:
    configured = get_settings().whatsapp_verify_token
    if (hub_mode != "subscribe" or not configured or not hub_challenge
            or not hub_verify_token or hub_verify_token != configured):
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return Response(content=hub_challenge, media_type="text/plain", status_code=200)

@app.post("/webhook/whatsapp", tags=["webhook"])
async def whatsapp_webhook(request: Request,
                           session: Annotated[Session, Depends(get_db_session)]) -> dict[str, object]:
    """Verify raw bytes, parse events, then run deterministic text workflows."""
    raw_body = await request.body()
    app_secret = get_settings().whatsapp_app_secret
    if app_secret and not valid_meta_signature(raw_body, request.headers.get("X-Hub-Signature-256"), app_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    client_key = request.client.host if request.client else "unknown"
    if not _webhook_limiter().allow(client_key):
        raise HTTPException(status_code=429, detail="Webhook rate limit exceeded")
    try:
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise HTTPException(status_code=400, detail="Malformed JSON") from None
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook body must be a JSON object")
    if payload.get("object") == "whatsapp_webhook":
        try:
            legacy = WhatsAppWebhookPayload.model_validate(payload)
        except ValidationError:
            raise HTTPException(status_code=422, detail="Invalid webhook payload") from None
        return {"status": "accepted", "validated_messages": len(legacy.messages)}
    try:
        events, ignored = parse_meta_events(payload)
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid Meta webhook envelope") from None
    responses = []
    asr = get_asr_provider()
    tts = get_tts_provider()
    for event in events:
        was_audio = event.message_type == "audio"
        sender_hash = hash_sender(event.sender_id)
        previous_session = session_store.get(sender_hash)
        if was_audio:
            try:
                asr_result = asr.transcribe(event.audio_id or "", event.audio_mime_type)
            except Exception:
                asr_result = None
            if (asr_result is None or not asr_result.transcript
                    or asr_result.confidence < 0.70):
                response = WorkflowAgentResponse(
                    intent="chitchat",
                    message="Maazrat, main aap ki voice note samajh nahi saka. Bara-e-karam apna paigham type kar dein ya dobara bhejein.",
                    confidence=0.1, handoff_required=False,
                )
                session_store.update(sender_hash, "audio_unavailable")
                responses.append(response.model_dump(mode="json"))
                continue
            event = event.model_copy(update={"message_type": "text", "text": asr_result.transcript})
        if event.message_type != "text" or not event.text:
            continue
        intent = classify_intent(event.text)
        effective_text = event.text
        if (intent in {"order_status", "refund", "return"} and previous_session
                and previous_session.last_order_reference
                and not extract_order_id(effective_text)):
            effective_text = f"{effective_text} {previous_session.last_order_reference}"
            event = event.model_copy(update={"text": effective_text})
        result = run_specialist(event, intent, session)
        session_store.update(sender_hash, intent, extract_order_id(effective_text))
        if intent in {"order_status", "return", "refund", "complaint"}:
            result.quick_replies = ["Track Order", "Return Item", "Talk to Human"]
        if was_audio:
            try:
                media_id = tts.synthesize(result.message)
            except Exception:
                media_id = None
            result.audio_payload = build_audio_payload(event.sender_id, media_id)
        responses.append(result.model_dump(mode="json"))
    return {
        "status": "accepted",
        "parsed_messages": len(events),
        "ignored_messages": ignored,
        "events": [event.model_dump(mode="json", exclude={"sender_id"}) for event in events],
        "responses": responses,
    }
