"""Explicit one-off database schema bootstrap command.

This uses SQLAlchemy ``create_all`` for an empty database only. It is not a
schema migration system and must not be used to evolve an existing schema.
"""

from zuban_ai.database import create_tables


def main() -> None:
    """Create missing tables outside the normal request lifecycle."""
    create_tables()
    print("Database schema bootstrap completed.")


if __name__ == "__main__":
    main()
