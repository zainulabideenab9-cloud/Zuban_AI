"""FastAPI entry point with secure Meta webhook and local commerce workflows."""
import hmac
import json
import logging
from pathlib import Path
from time import perf_counter
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from zuban_ai.agents import run_specialist
from zuban_ai.commerce import extract_order_id, hash_sender
from zuban_ai.config import get_settings
from zuban_ai.dashboard import router as dashboard_router
from zuban_ai.database import database_is_ready, get_db_session
from zuban_ai.observability import TRACE_HEADER, JsonFormatter, get_trace_id, log_event
from zuban_ai.outbound import (
    build_audio_payload,
    build_quick_reply_payload,
    build_text_payload,
)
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
from zuban_ai.schemas import ParsedWhatsAppEvent, WhatsAppWebhookPayload, WorkflowAgentResponse
from zuban_ai.sessions import InMemorySessionStore
from zuban_ai.webhook import count_meta_statuses, parse_meta_events, valid_meta_signature
from zuban_ai.whatsapp_client import WhatsAppAPIError, WhatsAppCloudAPIClient
from zuban_ai.whatsapp_dedup import (
    claim_inbound_message,
    mark_inbound_failed,
    mark_inbound_processed,
)

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.5.0")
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
    """Complete Meta's GET handshake without disclosing configured values."""
    configured = get_settings().whatsapp_verify_token
    if (
        hub_mode != "subscribe"
        or not configured
        or hub_verify_token is None
        or len(hub_verify_token) > 512
        or hub_challenge is None
        or len(hub_challenge) > 2048
        or not hmac.compare_digest(
            hub_verify_token.encode("utf-8"), configured.encode("utf-8")
        )
    ):
        raise HTTPException(status_code=403, detail="Webhook verification failed")
    return Response(content=hub_challenge, media_type="text/plain", status_code=200)


async def _read_limited_webhook_body(request: Request, max_bytes: int) -> bytes:
    """Read raw request bytes while enforcing a hard cap before buffering all data."""
    declared_length = request.headers.get("content-length")
    if declared_length is not None:
        try:
            if int(declared_length) > max_bytes:
                raise HTTPException(status_code=413, detail="Webhook body is too large")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length") from None

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail="Webhook body is too large")
        chunks.append(chunk)
    return b"".join(chunks)


async def _send_whatsapp_reply(payload: dict[str, object]) -> str | None:
    """Send one reply using runtime configuration; separated for offline tests."""
    return await WhatsAppCloudAPIClient(get_settings()).send_message(payload)


def _build_reply_payload(event: ParsedWhatsAppEvent, result: WorkflowAgentResponse) -> dict[str, object]:
    """Select the best available WhatsApp payload without exposing sender data."""
    if result.audio_payload:
        return result.audio_payload
    if result.quick_replies:
        return build_quick_reply_payload(event.sender_id, result.message)
    return build_text_payload(event.sender_id, result.message)


def _is_production() -> bool:
    return get_settings().environment.strip().lower() in {"prod", "production"}


@app.post("/webhook/whatsapp", tags=["webhook"])
async def whatsapp_webhook(
    request: Request,
    session: Annotated[Session, Depends(get_db_session)],
) -> dict[str, object]:
    """Verify, deduplicate, process and optionally deliver Meta webhook messages."""
    runtime = get_settings()
    raw_body = await _read_limited_webhook_body(
        request, runtime.whatsapp_webhook_max_body_bytes
    )

    app_secret = runtime.whatsapp_app_secret
    signatures = request.headers.getlist("X-Hub-Signature-256")
    if len(signatures) > 1:
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
    signature = signatures[0] if signatures else None
    if app_secret:
        if not valid_meta_signature(raw_body, signature, app_secret):
            raise HTTPException(status_code=401, detail="Invalid webhook signature")
    elif _is_production():
        raise HTTPException(status_code=503, detail="Webhook signature verification is not configured")
    elif not runtime.whatsapp_allow_unsigned_webhooks:
        raise HTTPException(status_code=401, detail="Webhook signature is required")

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
        status_count = count_meta_statuses(payload)
    except (ValueError, TypeError, AttributeError, ValidationError):
        raise HTTPException(status_code=400, detail="Invalid Meta webhook envelope") from None

    if status_count:
        log_event(
            logger,
            logging.INFO,
            "whatsapp_delivery_status_updates_received",
            trace_id=getattr(request.state, "trace_id", "unknown"),
            status_count=status_count,
        )
    if _is_production() and events and (
        not runtime.whatsapp_access_token or not runtime.whatsapp_phone_number_id
    ):
        raise HTTPException(status_code=503, detail="WhatsApp outbound configuration is incomplete")

    responses: list[dict[str, object]] = []
    processed_events: list[ParsedWhatsAppEvent] = []
    duplicate_count = 0
    asr = get_asr_provider()
    tts = get_tts_provider()
    for original_event in events:
        sender_hash = hash_sender(original_event.sender_id)
        try:
            claimed = claim_inbound_message(
                session,
                original_event.message_id,
                sender_hash,
                runtime.whatsapp_dedupe_lease_seconds,
            )
        except SQLAlchemyError:
            session.rollback()
            log_event(logger, logging.ERROR, "whatsapp_dedupe_store_unavailable",
                      trace_id=getattr(request.state, "trace_id", "unknown"))
            raise HTTPException(status_code=503, detail="Webhook message store is unavailable") from None
        if not claimed:
            duplicate_count += 1
            log_event(logger, logging.INFO, "whatsapp_duplicate_message_ignored",
                      trace_id=getattr(request.state, "trace_id", "unknown"))
            continue

        event = original_event
        was_audio = event.message_type == "audio"
        previous_session = session_store.get(sender_hash)
        fallback_response: WorkflowAgentResponse | None = None
        try:
            if was_audio:
                try:
                    asr_result = asr.transcribe(event.audio_id or "", event.audio_mime_type)
                except Exception:
                    asr_result = None
                if (
                    asr_result is None
                    or not asr_result.transcript
                    or asr_result.confidence < 0.70
                ):
                    fallback_response = WorkflowAgentResponse(
                        intent="chitchat",
                        message=(
                            "Maazrat, main aap ki voice note samajh nahi saka. "
                            "Bara-e-karam apna paigham type kar dein ya dobara bhejein."
                        ),
                        confidence=0.1,
                        handoff_required=False,
                    )
                    session_store.update(sender_hash, "audio_unavailable")
                else:
                    event = event.model_copy(update={
                        "message_type": "text",
                        "text": asr_result.transcript,
                    })

            if fallback_response is not None:
                result = fallback_response
            else:
                if event.message_type != "text" or not event.text:
                    mark_inbound_processed(session, original_event.message_id, "not_applicable")
                    continue
                intent = classify_intent(event.text)
                effective_text = event.text
                if (
                    intent in {"order_status", "refund", "return"}
                    and previous_session
                    and previous_session.last_order_reference
                    and not extract_order_id(effective_text)
                ):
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
                    result.audio_payload = build_audio_payload(original_event.sender_id, media_id)

            delivery_status = "not_configured"
            outbound_message_id: str | None = None
            if runtime.whatsapp_access_token and runtime.whatsapp_phone_number_id:
                outbound_payload = _build_reply_payload(original_event, result)
                try:
                    outbound_message_id = await _send_whatsapp_reply(outbound_payload)
                    delivery_status = "sent"
                except WhatsAppAPIError as exc:
                    delivery_status = "failed"
                    log_event(
                        logger,
                        logging.ERROR,
                        "whatsapp_outbound_delivery_failed",
                        trace_id=getattr(request.state, "trace_id", "unknown"),
                        status_code=exc.status_code,
                        error_code=exc.error_code,
                        error_subcode=exc.error_subcode,
                        error_type=exc.error_type,
                        retryable=exc.retryable,
                        attempts=exc.attempts,
                    )
                except Exception as exc:
                    delivery_status = "failed"
                    log_event(
                        logger,
                        logging.ERROR,
                        "whatsapp_outbound_client_error",
                        trace_id=getattr(request.state, "trace_id", "unknown"),
                        error_type=type(exc).__name__,
                    )

            mark_inbound_processed(session, original_event.message_id, delivery_status)
            response_data = result.model_dump(mode="json")
            response_data["delivery_status"] = delivery_status
            if outbound_message_id:
                response_data["outbound_message_id"] = outbound_message_id
            responses.append(response_data)
            processed_events.append(original_event)
            log_event(
                logger,
                logging.INFO,
                "whatsapp_message_processed",
                trace_id=getattr(request.state, "trace_id", "unknown"),
                intent=result.intent,
                delivery_status=delivery_status,
            )
        except HTTPException:
            mark_inbound_failed(session, original_event.message_id)
            raise
        except Exception as exc:
            session.rollback()
            try:
                mark_inbound_failed(session, original_event.message_id)
            except SQLAlchemyError:
                session.rollback()
            log_event(
                logger,
                logging.ERROR,
                "whatsapp_message_processing_failed",
                trace_id=getattr(request.state, "trace_id", "unknown"),
                error_type=type(exc).__name__,
            )
            raise HTTPException(status_code=500, detail="Webhook message processing failed") from None

    return {
        "status": "accepted",
        "parsed_messages": len(events),
        "ignored_messages": ignored,
        "duplicate_messages": duplicate_count,
        "parsed_statuses": status_count,
        "events": [event.model_dump(mode="json", exclude={"sender_id"}) for event in processed_events],
        "responses": responses,
    }
