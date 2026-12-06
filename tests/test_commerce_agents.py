import json
from pathlib import Path
import hashlib, hmac

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from zuban_ai.config import get_settings
from zuban_ai.database import get_session_factory, reset_database_caches, create_tables
from zuban_ai.models import Base, Complaint, Customer, ReturnRequest
from zuban_ai.commerce import (create_complaint, create_return_request, get_order_status,
    get_product_info, get_refund_status, seed_demo_data, hash_sender)
from zuban_ai.main import app

FIXTURES = Path(__file__).parent / "fixtures"

@pytest.fixture
def db_env(tmp_path, monkeypatch):
    db_file = tmp_path / "commerce-test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    get_settings.cache_clear(); reset_database_caches(); create_tables()
    _, factory = get_session_factory()
    with factory() as session:
        seed_demo_data(session)
        yield session
    get_settings.cache_clear(); reset_database_caches()

def test_order_found_and_not_found(db_env):
    assert get_order_status(db_env, "DEMO-ORDER-001").data["status"] == "shipped"
    assert not get_order_status(db_env, "DEMO-ORDER-404").found

def test_refund_status(db_env):
    result = get_refund_status(db_env, "DEMO-ORDER-001")
    assert result.found and result.data["status"] == "processing"

def test_return_creation_stores_hashed_sender(db_env):
    result = create_return_request(db_env, "DEMO-ORDER-001", "SYNTHETIC-SENDER-ABC", "size issue")
    assert result.found and result.data["status"] == "requested"
    row = db_env.scalar(select(ReturnRequest).where(ReturnRequest.request_id == result.data["request_id"]))
    assert row.customer_hash == hash_sender("SYNTHETIC-SENDER-ABC")
    assert "SYNTHETIC-SENDER-ABC" not in row.customer_hash

def test_product_lookup_by_id_and_query(db_env):
    assert get_product_info(db_env, product_id="DEMO-PROD-001").found
    assert get_product_info(db_env, query="Headphones").data["product_id"] == "DEMO-PROD-001"

def test_complaint_creation(db_env):
    result = create_complaint(db_env, "SYNTHETIC-SENDER-XYZ", "Synthetic demo complaint")
    assert result.found
    row = db_env.scalar(select(Complaint).where(Complaint.complaint_id == result.data["complaint_id"]))
    assert row.customer_hash == hash_sender("SYNTHETIC-SENDER-XYZ")

def test_unknown_order_agent_uses_handoff_fallback(db_env):
    from datetime import datetime, timezone
    from zuban_ai.agents import order_status_agent, FALLBACK_MESSAGE
    from zuban_ai.schemas import ParsedWhatsAppEvent
    from zuban_ai.router import classify_intent
    event = ParsedWhatsAppEvent(message_id="TEST-MSG", sender_id="SYNTHETIC-SENDER",
        timestamp=datetime.now(timezone.utc), message_type="text",
        text="Mera order DEMO-ORDER-404 kahan hai?")
    response = order_status_agent(event, classify_intent(event.text), db_env)
    assert response.message == FALLBACK_MESSAGE and response.handoff_required

def test_meta_text_webhook_runs_specialist_response(db_env, monkeypatch):
    # Use an isolated DB URL created by db_env and seed data in the same file.
    get_settings.cache_clear()
    payload = json.loads((FIXTURES / "meta_text_message.json").read_text())
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["text"]["body"] = (
        "Mera order DEMO-ORDER-001 kahan hai?")
    client = TestClient(app)
    response = client.post("/webhook/whatsapp", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["responses"][0]["intent"] == "order_status"
    assert "shipped" in data["responses"][0]["message"]
    assert data["responses"][0]["handoff_required"] is False

def test_statuses_only_still_acknowledged(db_env):
    payload = json.loads((FIXTURES / "meta_status_only.json").read_text())
    response = TestClient(app).post("/webhook/whatsapp", json=payload)
    assert response.status_code == 200
    assert response.json()["parsed_messages"] == 0

def test_invalid_signature_still_401(db_env, monkeypatch):
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "test-chunk3-secret")
    get_settings.cache_clear()
    body = (FIXTURES / "meta_text_message.json").read_bytes()
    response = TestClient(app).post("/webhook/whatsapp", content=body,
        headers={"X-Hub-Signature-256": "sha256=invalid", "Content-Type": "application/json"})
    assert response.status_code == 401


def test_free_text_pii_is_redacted_before_storage(db_env):
    result = create_complaint(db_env, "SYNTHETIC-SENDER-PII",
                              "Please call me at 0000000000 about this synthetic issue.")
    row = db_env.scalar(select(Complaint).where(Complaint.complaint_id == result.data["complaint_id"]))
    assert "0000000000" not in row.message
    assert "[redacted-number]" in row.message
