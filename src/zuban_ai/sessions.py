"""Conversation session interface and TTL-based in-memory implementation."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from threading import RLock
from typing import Protocol


@dataclass
class ConversationSession:
    sender_hash: str
    last_intent: str | None
    last_order_reference: str | None
    turn_count: int
    created_at: datetime
    updated_at: datetime


class SessionStore(Protocol):
    def get(self, sender_hash: str) -> ConversationSession | None: ...
    def update(self, sender_hash: str, intent: str, order_reference: str | None = None) -> ConversationSession: ...


class InMemorySessionStore:
    """Thread-safe process-local store; Redis can implement the same interface later."""
    def __init__(self, ttl_seconds: int = 1800):
        self.ttl_seconds = max(1, ttl_seconds)
        self._items: dict[str, ConversationSession] = {}
        self._lock = RLock()

    def get(self, sender_hash: str) -> ConversationSession | None:
        now = datetime.now(timezone.utc)
        with self._lock:
            item = self._items.get(sender_hash)
            if item is None:
                return None
            if now - item.updated_at >= timedelta(seconds=self.ttl_seconds):
                self._items.pop(sender_hash, None)
                return None
            return item

    def update(self, sender_hash: str, intent: str, order_reference: str | None = None) -> ConversationSession:
        now = datetime.now(timezone.utc)
        with self._lock:
            previous = self.get(sender_hash)
            item = ConversationSession(
                sender_hash=sender_hash,
                last_intent=intent,
                last_order_reference=order_reference or (previous.last_order_reference if previous else None),
                turn_count=(previous.turn_count + 1 if previous else 1),
                created_at=previous.created_at if previous else now,
                updated_at=now,
            )
            self._items[sender_hash] = item
            return item


def create_session_store(ttl_seconds: int = 1800) -> InMemorySessionStore:
    return InMemorySessionStore(ttl_seconds=ttl_seconds)
