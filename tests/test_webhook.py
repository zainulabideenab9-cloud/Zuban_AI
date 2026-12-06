from fastapi.testclient import TestClient

from zuban_ai.main import app

client = TestClient(app)


def test_text_webhook_payload_is_validated_and_acknowledged() -> None:
    response = client.post(
        "/webhook/whatsapp",
        json={
            "object": "whatsapp_webhook",
            "messages": [
                {
                    "id": "message-1",
                    "from": "synthetic-sender",
                    "timestamp": "2026-01-01T12:00:00Z",
                    "type": "text",
                    "text": {"body": "Mera order kahan hai?"},
                }
            ],
        },
    )
    assert response.status_code == 200
    assert response.json() == {"status": "accepted", "validated_messages": 1}


def test_audio_webhook_payload_is_validated_and_acknowledged() -> None:
    response = client.post(
        "/webhook/whatsapp",
        json={
            "object": "whatsapp_webhook",
            "messages": [
                {
                    "id": "message-2",
                    "from": "synthetic-sender",
                    "timestamp": "2026-01-01T12:00:00Z",
                    "type": "audio",
                    "audio": {"id": "media-placeholder", "mime_type": "audio/ogg"},
                }
            ],
        },
    )
    assert response.status_code == 200


def test_invalid_payload_is_rejected() -> None:
    response = client.post(
        "/webhook/whatsapp",
        json={"object": "whatsapp_webhook", "messages": [{"type": "text"}]},
    )
    assert response.status_code == 422
