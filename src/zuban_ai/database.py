"""Database engine/session helpers; SQLite locally and PostgreSQL-compatible."""
from functools import lru_cache
from weakref import WeakSet

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from zuban_ai.config import get_settings
from zuban_ai.models import Base

_cached_engines: WeakSet[Engine] = WeakSet()


@lru_cache(maxsize=8)
def _factory(database_url: str):
    kwargs = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
    engine = create_engine(database_url, connect_args=kwargs, pool_pre_ping=True)
    _cached_engines.add(engine)
    return engine, sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session_factory():
    return _factory(get_settings().database_url)


def create_tables() -> None:
    engine, _ = get_session_factory()
    Base.metadata.create_all(engine)


def get_db_session():
    """Yield a session without performing schema DDL during request handling.

    Initialize a new database explicitly with ``python -m zuban_ai.db_init``;
    schema migrations must be run as a separate deployment operation.
    """
    _, factory = get_session_factory()
    with factory() as session:
        yield session


def reset_database_caches() -> None:
    """Dispose cached engines before clearing them (primarily for isolated tests)."""
    for engine in list(_cached_engines):
        engine.dispose()
    _cached_engines.clear()
    _factory.cache_clear()


def database_is_ready() -> bool:
    """Check that a database session can execute a trivial SQL statement."""
    from sqlalchemy import text
    _, factory = get_session_factory()
    try:
        with factory() as session:
            session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
