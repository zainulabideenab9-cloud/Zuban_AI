"""Pure helpers for Meta webhook signature validation and event extraction."""
import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from zuban_ai.schemas import MetaWebhookEnvelope, ParsedWhatsAppEvent


def valid_meta_signature(raw_body: bytes, signature: str | None, app_secret: str) -> bool:
    """Compare Meta's X-Hub-Signature-256 header without exposing either value."""
    if not signature or not signature.startswith("sha256="):
        return False
    supplied = signature.partition("=")[2]
    expected = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, supplied)

def parse_meta_events(payload: dict[str, Any]) -> tuple[list[ParsedWhatsAppEvent], int]:
    """Return supported text/audio events and count other message types."""
    events: list[ParsedWhatsAppEvent] = []
    ignored = 0
    envelope = MetaWebhookEnvelope.model_validate(payload)
    if envelope.object != "whatsapp_business_account":
        raise ValueError("Unsupported webhook object")
    for entry in envelope.entry:
        for change in entry.changes:
            value = change.value.model_dump()
            # statuses are intentionally acknowledged and not treated as messages
            for message in value.get("messages", []) or []:
                msg_type = message.get("type")
                try:
                    if msg_type == "text":
                        body = message.get("text", {}).get("body")
                        if not isinstance(body, str) or not body.strip():
                            ignored += 1
                            continue
                        events.append(ParsedWhatsAppEvent(
                            message_id=str(message["id"]),
                            sender_id=str(message["from"]),
                            timestamp=datetime.fromtimestamp(int(message["timestamp"]), tz=timezone.utc),
                            message_type="text", text=body,
                        ))
                    elif msg_type == "audio":
                        audio = message.get("audio") or {}
                        if not audio.get("id"):
                            ignored += 1
                            continue
                        events.append(ParsedWhatsAppEvent(
                            message_id=str(message["id"]),
                            sender_id=str(message["from"]),
                            timestamp=datetime.fromtimestamp(int(message["timestamp"]), tz=timezone.utc),
                            message_type="audio", audio_id=str(audio["id"]),
                            audio_mime_type=audio.get("mime_type"),
                        ))
                    else:
                        ignored += 1
                except (KeyError, TypeError, ValueError, ValidationError):
                    ignored += 1
    return events, ignored
