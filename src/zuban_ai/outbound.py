"""Pure WhatsApp outbound payload builders; these functions never send messages."""
from typing import Any


def build_text_payload(recipient: str, text: str) -> dict[str, Any]:
    return {"messaging_product": "whatsapp", "recipient_type": "individual",
            "to": recipient, "type": "text", "text": {"preview_url": False, "body": text}}


def build_quick_reply_payload(recipient: str, body: str) -> dict[str, Any]:
    return {
        "messaging_product": "whatsapp", "recipient_type": "individual", "to": recipient,
        "type": "interactive",
        "interactive": {
            "type": "button", "body": {"text": body},
            "action": {"buttons": [
                {"type": "reply", "reply": {"id": "track_order", "title": "Track Order"}},
                {"type": "reply", "reply": {"id": "return_item", "title": "Return Item"}},
                {"type": "reply", "reply": {"id": "talk_to_human", "title": "Talk to Human"}},
            ]},
        },
    }


def build_audio_payload(recipient: str, media_id: str | None) -> dict[str, Any] | None:
    """Build an audio payload only when a provider returned a media ID."""
    if not media_id:
        return None
    return {"messaging_product": "whatsapp", "recipient_type": "individual",
            "to": recipient, "type": "audio", "audio": {"id": media_id}}


def build_template_payload(recipient: str, template_name: str = "hello_world",
                           language_code: str = "en_US") -> dict[str, Any]:
    """Build a WhatsApp-approved template message, suitable for first live tests."""
    if not recipient.strip():
        raise ValueError("recipient is required")
    if not template_name.strip() or not language_code.strip():
        raise ValueError("template name and language code are required")
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
        },
    }
