import base64
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from zuban_ai.config import get_settings
from zuban_ai.database import create_tables, reset_database_caches
from zuban_ai.main import _webhook_limiter, app
from zuban_ai.observability import JsonFormatter, get_trace_id
from zuban_ai.pii import LocalTestAesGcm
from zuban_ai.rate_limit import InMemoryRateLimiter

client = TestClient(app)
FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(autouse=True)
def isolated_webhook_database(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'hardening.db').as_posix()}")
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    get_settings.cache_clear()
    reset_database_caches()
    create_tables()
    yield
    get_settings.cache_clear()
    reset_database_caches()


def test_trace_id_is_propagated_and_invalid_value_replaced():
    response = client.get("/health/live", headers={"X-Request-ID": "trace-test-123"})
    assert response.headers["X-Request-ID"] == "trace-test-123"
    assert response.json()["status"] == "live"
    assert get_trace_id("bad trace id") != "bad trace id"


def test_readiness_checks_database_and_registry(monkeypatch):
    monkeypatch.setenv("MODEL_REGISTRY_PATH", "data/registry/models.json")
    get_settings.cache_clear()
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"database": True, "model_registry": True},
    }
    get_settings.cache_clear()


def test_aes_gcm_round_trip_uses_test_environment_key(monkeypatch):
    key = base64.b64encode(b"0123456789abcdef0123456789abcdef").decode()
    monkeypatch.setenv("ENVIRONMENT", "test")
    monkeypatch.setenv("ZUBAN_TEST_ENCRYPTION_KEY", key)
    cipher = LocalTestAesGcm()
    encrypted = cipher.encrypt(b"synthetic pii fixture")
    assert encrypted != "synthetic pii fixture"
    assert cipher.decrypt(encrypted) == b"synthetic pii fixture"


def test_rate_limiter_blocks_after_configured_limit():
    limiter = InMemoryRateLimiter(limit=2, window_seconds=60)
    assert limiter.allow("synthetic-client", now=1)
    assert limiter.allow("synthetic-client", now=2)
    assert not limiter.allow("synthetic-client", now=3)
    assert limiter.allow("synthetic-client", now=62)


def test_webhook_endpoint_returns_429_when_limit_exceeded(monkeypatch):
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    monkeypatch.setenv("WEBHOOK_RATE_LIMIT_PER_MINUTE", "1")
    get_settings.cache_clear()
    _webhook_limiter().reset()
    body = (FIXTURES / "meta_text_message.json").read_bytes()
    first = client.post("/webhook/whatsapp", content=body, headers={"Content-Type": "application/json"})
    second = client.post("/webhook/whatsapp", content=body, headers={"Content-Type": "application/json"})
    assert first.status_code == 200
    assert second.status_code == 429
    _webhook_limiter().reset()
    get_settings.cache_clear()


def test_structured_log_drops_sensitive_fields():
    import logging
    record = logging.LogRecord("test", logging.INFO, "", 0, "safe_event", (), None)
    record.structured_fields = {
        "trace_id": "trace-1", "phone_number": "+15551234567",
        "signature": "secret-signature", "status_code": 200,
    }
    rendered = JsonFormatter().format(record)
    data = json.loads(rendered)
    assert data["trace_id"] == "trace-1"
    assert data["status_code"] == 200
    assert "+15551234567" not in rendered
    assert "secret-signature" not in rendered
