import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from zuban_ai import main
from zuban_ai.commerce import seed_demo_data
from zuban_ai.config import get_settings
from zuban_ai.database import create_tables, get_session_factory, reset_database_caches
from zuban_ai.outbound import build_audio_payload, build_quick_reply_payload, build_text_payload
from zuban_ai.providers import FakeASR, FakeTTS, UnavailableASR
from zuban_ai.sessions import InMemorySessionStore

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def seeded_app_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'ux.db').as_posix()}")
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    get_settings.cache_clear()
    reset_database_caches()
    create_tables()
    _, factory = get_session_factory()
    with factory() as db:
        seed_demo_data(db)
    main.session_store = InMemorySessionStore(ttl_seconds=1800)
    yield
    get_settings.cache_clear()
    reset_database_caches()


def test_fake_asr_success_routes_to_order_agent(seeded_app_db, monkeypatch):
    monkeypatch.setattr(main, "get_asr_provider",
                        lambda: FakeASR({"TEST_MEDIA_ID": "Mera order DEMO-ORDER-001 kahan hai?"}))
    payload = json.loads((FIXTURES / "meta_audio_message.json").read_text())
    response = TestClient(main.app).post("/webhook/whatsapp", json=payload)
    assert response.status_code == 200
    result = response.json()["responses"][0]
    assert result["intent"] == "order_status"
    assert "shipped" in result["message"]


def test_asr_unavailable_returns_type_or_retry_fallback(seeded_app_db, monkeypatch):
    monkeypatch.setattr(main, "get_asr_provider", UnavailableASR)
    payload = json.loads((FIXTURES / "meta_audio_message.json").read_text())
    response = TestClient(main.app).post("/webhook/whatsapp", json=payload)
    assert response.status_code == 200
    result = response.json()["responses"][0]
    assert "type kar dein" in result["message"]
    assert result["handoff_required"] is False


def test_audio_provider_exception_does_not_crash(seeded_app_db, monkeypatch):
    class BrokenASR:
        def transcribe(self, media_id, mime_type=None):
            raise RuntimeError("provider unavailable")
    monkeypatch.setattr(main, "get_asr_provider", BrokenASR)
    payload = json.loads((FIXTURES / "meta_audio_message.json").read_text())
    response = TestClient(main.app).post("/webhook/whatsapp", json=payload)
    assert response.status_code == 200
    assert response.json()["responses"][0]["handoff_required"] is False


def test_quick_reply_payload_shape():
    payload = build_quick_reply_payload("SYNTHETIC_RECIPIENT", "Aap kis cheez mein madad chahte hain?")
    buttons = payload["interactive"]["action"]["buttons"]
    assert payload["type"] == "interactive"
    assert [button["reply"]["title"] for button in buttons] == [
        "Track Order", "Return Item", "Talk to Human"
    ]
    assert build_text_payload("SYNTHETIC_RECIPIENT", "Salam")["type"] == "text"


def test_audio_payload_only_when_media_id_exists():
    assert build_audio_payload("SYNTHETIC_RECIPIENT", None) is None
    assert build_audio_payload("SYNTHETIC_RECIPIENT", "TEST_GENERATED_MEDIA_ID")["audio"]["id"] == "TEST_GENERATED_MEDIA_ID"
    assert FakeTTS().synthesize("demo") is None
    assert FakeTTS("TEST_GENERATED_MEDIA_ID").synthesize("demo") == "TEST_GENERATED_MEDIA_ID"


def test_session_remembers_order_reference_across_turns():
    store = InMemorySessionStore(ttl_seconds=60)
    first = store.update("a" * 64, "order_status", "DEMO-ORDER-001")
    second = store.update("a" * 64, "refund", None)
    assert first.turn_count == 1
    assert second.turn_count == 2
    assert second.last_order_reference == "DEMO-ORDER-001"
    assert second.sender_hash == "a" * 64


def test_session_expiry():
    store = InMemorySessionStore(ttl_seconds=60)
    item = store.update("b" * 64, "chitchat")
    item.updated_at = datetime.now(timezone.utc) - timedelta(seconds=61)
    assert store.get("b" * 64) is None


def test_text_webhook_includes_quick_replies(seeded_app_db):
    payload = json.loads((FIXTURES / "meta_text_message.json").read_text())
    payload["entry"][0]["changes"][0]["value"]["messages"][0]["text"]["body"] = (
        "Mera order DEMO-ORDER-001 kahan hai?")
    response = TestClient(main.app).post("/webhook/whatsapp", json=payload)
    assert response.status_code == 200
    assert response.json()["responses"][0]["quick_replies"] == [
        "Track Order", "Return Item", "Talk to Human"
    ]


def test_statuses_only_remains_200(seeded_app_db):
    payload = json.loads((FIXTURES / "meta_status_only.json").read_text())
    assert TestClient(main.app).post("/webhook/whatsapp", json=payload).status_code == 200


def test_low_confidence_asr_uses_safe_fallback(seeded_app_db, monkeypatch):
    monkeypatch.setattr(main, "get_asr_provider",
                        lambda: FakeASR({"TEST_MEDIA_ID": "Mera order DEMO-ORDER-001 kahan hai?"}, confidence=0.2))
    payload = json.loads((FIXTURES / "meta_audio_message.json").read_text())
    response = TestClient(main.app).post("/webhook/whatsapp", json=payload)
    result = response.json()["responses"][0]
    assert response.status_code == 200
    assert "type kar dein" in result["message"]
    assert result["handoff_required"] is False


def test_session_order_reference_reused_on_followup_turn(seeded_app_db):
    payload = json.loads((FIXTURES / "meta_text_message.json").read_text())
    message = payload["entry"][0]["changes"][0]["value"]["messages"][0]
    message["text"]["body"] = "Mera order DEMO-ORDER-001 kahan hai?"
    client = TestClient(main.app)
    first = client.post("/webhook/whatsapp", json=payload)
    message["id"] = "wamid.TEST_SECOND_TURN"
    message["text"]["body"] = "Mera order ka status bata dein"
    second = client.post("/webhook/whatsapp", json=payload)
    assert first.status_code == second.status_code == 200
    assert "shipped" in second.json()["responses"][0]["message"]


def test_audio_response_has_media_payload_only_when_tts_returns_id(seeded_app_db, monkeypatch):
    monkeypatch.setattr(main, "get_asr_provider",
                        lambda: FakeASR({"TEST_MEDIA_ID": "Mera order DEMO-ORDER-001 kahan hai?"}))
    monkeypatch.setattr(main, "get_tts_provider", lambda: FakeTTS("TEST_TTS_MEDIA_ID"))
    payload = json.loads((FIXTURES / "meta_audio_message.json").read_text())
    response = TestClient(main.app).post("/webhook/whatsapp", json=payload)
    result = response.json()["responses"][0]
    assert result["audio_payload"]["audio"]["id"] == "TEST_TTS_MEDIA_ID"
