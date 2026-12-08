"""Database-backed inbound message claims for webhook idempotency."""
from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zuban_ai.models import WhatsAppInboundMessage


def claim_inbound_message(
    session: Session,
    message_id: str,
    sender_hash: str,
    lease_seconds: int = 300,
) -> bool:
    """Claim a provider message once; reclaim failed or expired processing rows."""
    now = time.time()
    existing = session.scalar(
        select(WhatsAppInboundMessage).where(WhatsAppInboundMessage.message_id == message_id)
    )
    if existing is not None:
        if existing.status == "processed":
            return False
        if existing.status == "processing" and now - existing.updated_at < lease_seconds:
            return False
        existing.status = "processing"
        existing.delivery_status = "pending"
        existing.sender_hash = sender_hash
        existing.updated_at = now
        session.commit()
        return True

    session.add(WhatsAppInboundMessage(
        message_id=message_id,
        sender_hash=sender_hash,
        status="processing",
        delivery_status="pending",
        created_at=now,
        updated_at=now,
    ))
    try:
        session.commit()
        return True
    except IntegrityError:
        session.rollback()
        existing = session.scalar(
            select(WhatsAppInboundMessage).where(WhatsAppInboundMessage.message_id == message_id)
        )
        if existing is None or existing.status == "processed":
            return False
        if existing.status == "processing" and now - existing.updated_at < lease_seconds:
            return False
        existing.status = "processing"
        existing.sender_hash = sender_hash
        existing.updated_at = now
        session.commit()
        return True


def mark_inbound_processed(session: Session, message_id: str, delivery_status: str) -> None:
    row = session.scalar(
        select(WhatsAppInboundMessage).where(WhatsAppInboundMessage.message_id == message_id)
    )
    if row is not None:
        row.status = "processed"
        row.delivery_status = delivery_status
        row.updated_at = time.time()
        session.commit()


def mark_inbound_failed(session: Session, message_id: str) -> None:
    row = session.scalar(
        select(WhatsAppInboundMessage).where(WhatsAppInboundMessage.message_id == message_id)
    )
    if row is not None:
        row.status = "failed"
        row.delivery_status = "failed"
        row.updated_at = time.time()
        session.commit()
