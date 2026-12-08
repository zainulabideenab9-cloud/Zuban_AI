import hashlib
import hmac
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from zuban_ai.config import get_settings
from zuban_ai.database import create_tables, reset_database_caches
from zuban_ai.main import app

client = TestClient(app)
FIXTURES = Path(__file__).parent / "fixtures"
SECRET = "test-app-secret"

def fixture_bytes(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()

def signature(body: bytes) -> str:
    digest = hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"

@pytest.fixture(autouse=True)
def clear_settings(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'webhook-security.db').as_posix()}")
    monkeypatch.delenv("WHATSAPP_VERIFY_TOKEN", raising=False)
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    get_settings.cache_clear()
    reset_database_caches()
    create_tables()
    yield
    get_settings.cache_clear()
    reset_database_caches()

def test_valid_verification_handshake(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
    get_settings.cache_clear()
    response = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "test-verify-token",
        "hub.challenge": "test-challenge-123",
    })
    assert response.status_code == 200
    assert response.text == "test-challenge-123"

def test_invalid_verification_token_is_forbidden(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
    get_settings.cache_clear()
    response = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "wrong-token",
        "hub.challenge": "test-challenge",
    })
    assert response.status_code == 403

def test_valid_signature_parses_meta_text_message(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = fixture_bytes("meta_text_message.json")
    response = client.post("/webhook/whatsapp", content=body, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": signature(body),
    })
    assert response.status_code == 200
    data = response.json()
    assert data["parsed_messages"] == 1
    assert data["events"][0]["message_type"] == "text"
    assert data["events"][0]["text"] == "Mera order kahan hai?"
    assert "sender_id" not in data["events"][0]

def test_invalid_signature_returns_401(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = fixture_bytes("meta_text_message.json")
    response = client.post("/webhook/whatsapp", content=body, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": "sha256=invalid",
    })
    assert response.status_code == 401

def test_missing_signature_returns_401_when_secret_configured(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    response = client.post("/webhook/whatsapp", content=fixture_bytes("meta_text_message.json"))
    assert response.status_code == 401

def test_statuses_only_payload_acknowledged(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = fixture_bytes("meta_status_only.json")
    response = client.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": signature(body)})
    assert response.status_code == 200
    assert response.json()["parsed_messages"] == 0

def test_audio_message_is_parsed(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = fixture_bytes("meta_audio_message.json")
    response = client.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": signature(body)})
    assert response.status_code == 200
    event = response.json()["events"][0]
    assert event["message_type"] == "audio"
    assert event["audio_id"] == "TEST_MEDIA_ID"
    assert event["audio_mime_type"] == "audio/ogg"

def test_malformed_json_is_rejected_safely(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = b'{"object":'
    response = client.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": signature(body)})
    assert response.status_code == 400

def test_unsupported_message_type_is_acknowledged(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = fixture_bytes("meta_unsupported_message.json")
    response = client.post("/webhook/whatsapp", content=body, headers={"X-Hub-Signature-256": signature(body)})
    assert response.status_code == 200
    assert response.json()["parsed_messages"] == 0
    assert response.json()["ignored_messages"] == 1


def test_signature_helper_rejects_malformed_hex_prefix_whitespace_and_body_changes():
    from zuban_ai.webhook import valid_meta_signature

    body = b'{"signed":true}'
    good = signature(body)
    assert valid_meta_signature(body, good, SECRET)
    assert not valid_meta_signature(body, good.upper(), SECRET)
    assert not valid_meta_signature(body, "SHA256=" + good.split("=", 1)[1], SECRET)
    assert not valid_meta_signature(body, " " + good, SECRET)
    assert not valid_meta_signature(body, good[:-1], SECRET)
    assert not valid_meta_signature(body + b" ", good, SECRET)
    assert not valid_meta_signature(body, good, "")
    assert not valid_meta_signature(body, None, SECRET)


def test_missing_signature_is_rejected_when_unsigned_dev_mode_is_disabled(monkeypatch):
    monkeypatch.setenv("WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS", "false")
    get_settings.cache_clear()
    response = client.post("/webhook/whatsapp", content=fixture_bytes("meta_status_only.json"))
    assert response.status_code == 401
    get_settings.cache_clear()


def test_multiple_signature_headers_are_rejected(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    body = fixture_bytes("meta_status_only.json")
    good = signature(body)
    response = client.post("/webhook/whatsapp", content=body, headers=[
        ("X-Hub-Signature-256", good), ("X-Hub-Signature-256", good),
    ])
    assert response.status_code == 401


def test_webhook_rejects_oversized_body(monkeypatch):
    monkeypatch.setenv("WHATSAPP_WEBHOOK_MAX_BODY_BYTES", "10")
    get_settings.cache_clear()
    response = client.post("/webhook/whatsapp", content=b"{" + b" " * 20 + b"}")
    assert response.status_code == 413
    get_settings.cache_clear()


def test_verification_rejects_missing_challenge_and_wrong_mode(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
    get_settings.cache_clear()
    missing = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "test-verify-token",
    })
    wrong_mode = client.get("/webhook/whatsapp", params={
        "hub.mode": "unsubscribe", "hub.verify_token": "test-verify-token",
        "hub.challenge": "challenge",
    })
    assert missing.status_code == 403
    assert wrong_mode.status_code == 403
    get_settings.cache_clear()


def test_meta_message_without_provider_message_id_is_ignored(monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", SECRET)
    get_settings.cache_clear()
    payload = json.loads(fixture_bytes("meta_text_message.json"))
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["id"] = None
    body = json.dumps(payload).encode()
    response = client.post("/webhook/whatsapp", content=body, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": signature(body),
    })
    assert response.status_code == 200
    assert response.json()["parsed_messages"] == 0
    assert response.json()["ignored_messages"] == 1


def test_verification_rejects_non_ascii_token_without_server_error(monkeypatch):
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "test-verify-token")
    get_settings.cache_clear()
    response = client.get("/webhook/whatsapp", params={
        "hub.mode": "subscribe", "hub.verify_token": "☃", "hub.challenge": "challenge",
    })
    assert response.status_code == 403
    get_settings.cache_clear()
