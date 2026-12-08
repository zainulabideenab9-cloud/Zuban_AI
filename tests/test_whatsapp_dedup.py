from __future__ import annotations

import time

import pytest
from sqlalchemy import select

from zuban_ai.config import get_settings
from zuban_ai.database import create_tables, get_session_factory, reset_database_caches
from zuban_ai.models import WhatsAppInboundMessage
from zuban_ai.whatsapp_dedup import (
    claim_inbound_message,
    mark_inbound_failed,
    mark_inbound_processed,
)


@pytest.fixture

def db_session(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'dedup.db').as_posix()}")
    get_settings.cache_clear()
    reset_database_caches()
    create_tables()
    _, factory = get_session_factory()
    with factory() as session:
        yield session
    get_settings.cache_clear()
    reset_database_caches()


def test_claim_prevents_reprocessing_until_failed_or_lease_expiry(db_session):
    assert claim_inbound_message(db_session, "wamid.dedup.1", "a" * 64, lease_seconds=60)
    assert not claim_inbound_message(db_session, "wamid.dedup.1", "a" * 64, lease_seconds=60)
    mark_inbound_failed(db_session, "wamid.dedup.1")
    assert claim_inbound_message(db_session, "wamid.dedup.1", "a" * 64, lease_seconds=60)
    row = db_session.scalar(select(WhatsAppInboundMessage).where(
        WhatsAppInboundMessage.message_id == "wamid.dedup.1"
    ))
    row.updated_at = time.time() - 120
    db_session.commit()
    assert claim_inbound_message(db_session, "wamid.dedup.1", "a" * 64, lease_seconds=60)


def test_processed_message_is_never_claimed_again(db_session):
    assert claim_inbound_message(db_session, "wamid.dedup.2", "b" * 64)
    mark_inbound_processed(db_session, "wamid.dedup.2", "sent")
    assert not claim_inbound_message(db_session, "wamid.dedup.2", "b" * 64)
    row = db_session.scalar(select(WhatsAppInboundMessage).where(
        WhatsAppInboundMessage.message_id == "wamid.dedup.2"
    ))
    assert row.status == "processed"
    assert row.delivery_status == "sent"
