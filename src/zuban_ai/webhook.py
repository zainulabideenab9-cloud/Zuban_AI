"""Pure helpers for Meta webhook signature validation and event extraction."""
import hashlib
import hmac
import re
from datetime import datetime, timezone
from typing import Any

from pydantic import ValidationError

from zuban_ai.schemas import MetaWebhookEnvelope, ParsedWhatsAppEvent

_META_SIGNATURE_RE = re.compile(r"^sha256=[0-9a-f]{64}$")


def valid_meta_signature(raw_body: bytes, signature: str | None, app_secret: str) -> bool:
    """Validate Meta's exact raw-body HMAC-SHA256 signature in constant time."""
    if not isinstance(raw_body, bytes) or not isinstance(app_secret, str) or not app_secret:
        return False
    if not isinstance(signature, str) or not _META_SIGNATURE_RE.fullmatch(signature):
        return False
    expected = hmac.new(app_secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    supplied = signature.removeprefix("sha256=")
    return hmac.compare_digest(expected, supplied)


def count_meta_statuses(payload: dict[str, Any]) -> int:
    """Count status callbacks without logging or exposing recipient identifiers."""
    envelope = MetaWebhookEnvelope.model_validate(payload)
    if envelope.object != "whatsapp_business_account":
        raise ValueError("Unsupported webhook object")
    return sum(len(change.value.statuses) for entry in envelope.entry for change in entry.changes)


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
            # Statuses are intentionally acknowledged and not treated as messages.
            for message in value.get("messages", []) or []:
                msg_type = message.get("type")
                message_id = message.get("id")
                sender_id = message.get("from")
                if (
                    not isinstance(message_id, str)
                    or not message_id.strip()
                    or not isinstance(sender_id, str)
                    or not sender_id.strip()
                ):
                    ignored += 1
                    continue
                try:
                    timestamp = datetime.fromtimestamp(
                        int(message["timestamp"]), tz=timezone.utc
                    )
                    if msg_type == "text":
                        body = message.get("text", {}).get("body")
                        if not isinstance(body, str) or not body.strip():
                            ignored += 1
                            continue
                        events.append(ParsedWhatsAppEvent(
                            message_id=message_id,
                            sender_id=sender_id,
                            timestamp=timestamp,
                            message_type="text",
                            text=body,
                        ))
                    elif msg_type == "audio":
                        audio = message.get("audio") or {}
                        if not audio.get("id"):
                            ignored += 1
                            continue
                        events.append(ParsedWhatsAppEvent(
                            message_id=message_id,
                            sender_id=sender_id,
                            timestamp=timestamp,
                            message_type="audio",
                            audio_id=str(audio["id"]),
                            audio_mime_type=audio.get("mime_type"),
                        ))
                    else:
                        ignored += 1
                except (AttributeError, KeyError, TypeError, ValueError, ValidationError, OverflowError):
                    ignored += 1
    return events, ignored
