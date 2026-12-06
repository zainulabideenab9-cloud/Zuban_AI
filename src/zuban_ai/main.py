"""FastAPI entry point with secure Meta webhook and local commerce workflows."""
import json
from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy.orm import Session
from zuban_ai.agents import run_specialist
from zuban_ai.config import get_settings
from zuban_ai.commerce import extract_order_id, hash_sender
from zuban_ai.database import get_db_session
from zuban_ai.router import classify_intent
from zuban_ai.schemas import WhatsAppWebhookPayload, WorkflowAgentResponse
from zuban_ai.webhook import parse_meta_events, valid_meta_signature
from zuban_ai.providers import (
    ASRProvider, FakeASR, FakeTTS, TTSProvider, UnavailableASR, UnavailableTTS,
)
from zuban_ai.outbound import build_audio_payload
from zuban_ai.sessions import InMemorySessionStore

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.4.0")
session_store = InMemorySessionStore(settings.conversation_session_ttl_seconds)


def get_asr_provider() -> ASRProvider:
    """Select an offline fake or the safe unavailable adapter by environment."""
    return FakeASR() if get_settings().asr_provider.lower() == "fake" else UnavailableASR()


def get_tts_provider() -> TTSProvider:
    """Select an offline fake or unavailable adapter; neither performs network I/O."""
    return FakeTTS() if get_settings().tts_provider.lower() == "fake" else UnavailableTTS()


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "zuban-ai"}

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
                           session: Session = Depends(get_db_session)) -> dict[str, object]:
    """Verify raw bytes, parse events, then run deterministic text workflows."""
    raw_body = await request.body()
    app_secret = get_settings().whatsapp_app_secret
    if app_secret and not valid_meta_signature(raw_body, request.headers.get("X-Hub-Signature-256"), app_secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")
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
