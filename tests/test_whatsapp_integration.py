from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from zuban_ai import main
from zuban_ai.config import get_settings
from zuban_ai.database import create_tables, get_session_factory, reset_database_caches
from zuban_ai.models import WhatsAppInboundMessage
from zuban_ai.observability import JsonFormatter
from zuban_ai.whatsapp_client import WhatsAppAPIError

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture

def isolated_app(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'whatsapp.db').as_posix()}")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("WHATSAPP_ALLOW_UNSIGNED_WEBHOOKS", "true")
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    monkeypatch.delenv("WHATSAPP_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("WHATSAPP_PHONE_NUMBER_ID", raising=False)
    get_settings.cache_clear()
    reset_database_caches()
    create_tables()
    main._webhook_limiter().reset()
    yield TestClient(main.app)
    main._webhook_limiter().reset()
    get_settings.cache_clear()
    reset_database_caches()


def message_payload(message_id="wamid.CHUNK10.TEST", text="Salam"):
    payload = json.loads((FIXTURES / "meta_text_message.json").read_text())
    message = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    message["id"] = message_id
    message["text"]["body"] = text
    return payload


def test_incoming_message_is_sent_to_meta_client_when_configured(isolated_app, monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "fake-token-for-test")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456789")
    get_settings.cache_clear()
    sent = []

    async def fake_send(payload):
        sent.append(payload)
        return "wamid.OUTBOUND.TEST"

    monkeypatch.setattr(main, "_send_whatsapp_reply", fake_send)
    response = isolated_app.post("/webhook/whatsapp", json=message_payload(text="Mera order kahan hai?"))
    assert response.status_code == 200
    data = response.json()
    assert data["responses"][0]["delivery_status"] == "sent"
    assert data["responses"][0]["outbound_message_id"] == "wamid.OUTBOUND.TEST"
    assert len(sent) == 1
    assert sent[0]["to"] == "TEST_SENDER_ID"
    assert sent[0]["type"] == "interactive"


def test_duplicate_inbound_message_is_not_processed_or_sent_twice(isolated_app, monkeypatch):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "fake-token-for-test")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456789")
    get_settings.cache_clear()
    calls = []

    async def fake_send(payload):
        calls.append(payload)
        return "wamid.OUTBOUND.ONCE"

    monkeypatch.setattr(main, "_send_whatsapp_reply", fake_send)
    payload = message_payload()
    first = isolated_app.post("/webhook/whatsapp", json=payload)
    second = isolated_app.post("/webhook/whatsapp", json=payload)
    assert first.status_code == second.status_code == 200
    assert first.json()["parsed_messages"] == 1
    assert second.json()["duplicate_messages"] == 1
    assert second.json()["responses"] == []
    assert len(calls) == 1
    _, factory = get_session_factory()
    with factory() as db:
        row = db.scalar(select(WhatsAppInboundMessage).where(
            WhatsAppInboundMessage.message_id == "wamid.CHUNK10.TEST"
        ))
        assert row.status == "processed"
        assert row.delivery_status == "sent"


def test_outbound_api_failure_is_sanitized_and_webhook_acknowledges(isolated_app, monkeypatch, caplog):
    monkeypatch.setenv("WHATSAPP_ACCESS_TOKEN", "fake-token-for-test")
    monkeypatch.setenv("WHATSAPP_PHONE_NUMBER_ID", "123456789")
    get_settings.cache_clear()

    async def fail_send(_payload):
        raise WhatsAppAPIError(
            "Meta API rejected the message request", status_code=400,
            error_code=100, error_type="OAuthException",
        )

    monkeypatch.setattr(main, "_send_whatsapp_reply", fail_send)
    with caplog.at_level(logging.ERROR, logger="zuban_ai.requests"):
        response = isolated_app.post("/webhook/whatsapp", json=message_payload())
    assert response.status_code == 200
    assert response.json()["responses"][0]["delivery_status"] == "failed"
    assert "fake-token-for-test" not in caplog.text
    assert "TEST_SENDER_ID" not in caplog.text


def test_no_outbound_credentials_keeps_local_workflow_offline(isolated_app, monkeypatch):
    calls = []

    async def fake_send(payload):
        calls.append(payload)
        return "not-expected"

    monkeypatch.setattr(main, "_send_whatsapp_reply", fake_send)
    response = isolated_app.post("/webhook/whatsapp", json=message_payload())
    assert response.status_code == 200
    assert response.json()["responses"][0]["delivery_status"] == "not_configured"
    assert calls == []


def test_production_fails_closed_without_app_secret(monkeypatch, isolated_app):
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    response = isolated_app.post("/webhook/whatsapp", json=message_payload())
    assert response.status_code == 503
    assert response.json()["detail"] == "Webhook signature verification is not configured"


def test_production_requires_outbound_settings_for_message_events(monkeypatch, isolated_app):
    import hashlib
    import hmac

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "production-test-secret")
    monkeypatch.setenv("WHATSAPP_VERIFY_TOKEN", "production-verify-token")
    get_settings.cache_clear()
    body = json.dumps(message_payload()).encode()
    signature = "sha256=" + hmac.new(b"production-test-secret", body, hashlib.sha256).hexdigest()
    response = isolated_app.post("/webhook/whatsapp", content=body, headers={
        "Content-Type": "application/json", "X-Hub-Signature-256": signature,
    })
    assert response.status_code == 503
    assert response.json()["detail"] == "WhatsApp outbound configuration is incomplete"


def test_webhook_only_app_does_not_mount_dashboard():
    from zuban_ai.webhook_app import app

    paths = {route.path for route in app.routes}
    assert "/webhook/whatsapp" in paths
    assert "/health/live" in paths
    assert "/dashboard" not in paths
    assert "/api/eval/latest" not in paths
    assert "/docs" not in paths
    assert "/openapi.json" not in paths


def test_structured_logger_filters_recipient_and_phone_number_id():
    record = logging.LogRecord("test", logging.INFO, "", 0, "safe_event", (), None)
    record.structured_fields = {
        "recipient": "923001234567", "phone_number_id": "123456789",
        "status_code": 200, "delivery_status": "sent",
    }
    rendered = JsonFormatter().format(record)
    assert "923001234567" not in rendered
    assert "123456789" not in rendered
    assert '"status_code":200' in rendered
    assert '"delivery_status":"sent"' in rendered
