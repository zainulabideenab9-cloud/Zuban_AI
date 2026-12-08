"""Explicit one-off additive database schema bootstrap command.

SQLAlchemy ``create_all`` creates missing tables (including the Chunk 10
WhatsApp inbound idempotency table) but does not alter existing tables. It is
not a general schema migration system; review each schema change before use.
"""

from zuban_ai.database import create_tables


def main() -> None:
    """Create missing tables outside the normal request lifecycle."""
    create_tables()
    print("Database schema bootstrap completed.")


if __name__ == "__main__":
    main()
