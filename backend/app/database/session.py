"""Async SQLAlchemy engine, session factory, and connectivity utilities."""

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings


def _build_engine(database_url: str) -> AsyncEngine:
    """Create an async SQLAlchemy engine configured for SQLite or PostgreSQL."""
    connect_args: dict[str, Any] = {}
    if database_url.lower().startswith("sqlite"):
        connect_args["check_same_thread"] = False

    engine = create_async_engine(
        database_url,
        echo=False,
        future=True,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

    if database_url.lower().startswith("sqlite"):
        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


engine: AsyncEngine = _build_engine(settings.DATABASE_URL)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    async with AsyncSessionLocal() as session:
        yield session


async def check_db_connection(target_engine: AsyncEngine | None = None) -> tuple[bool, str, str]:
    """Verify database connectivity with a lightweight SELECT 1 probe."""
    active_engine = target_engine or engine
    dialect = active_engine.dialect.name
    try:
        async with active_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True, dialect, "connected"
    except Exception as exc:  # pragma: no cover - defensive fallback
        return False, dialect, f"connection error: {type(exc).__name__}"
