"""Phase 2 foundation tests: app startup, DB, config, and Hindsight resilience."""

import logging

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import Settings
from app.core.logging import SecretRedactionFilter
from app.database.base import Base
from app.database.session import check_db_connection
from app.main import app
from app.memory.hindsight_service import HindsightMemoryService
from app.models.system import SystemBootstrap


@pytest.mark.asyncio
async def test_root_and_health_endpoints():
    """Verify FastAPI starts and reports honest DB, LLM, and Hindsight status."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        root_res = await client.get("/")
        assert root_res.status_code == 200
        root_json = root_res.json()
        assert root_json["app"] == "NIDHI AI"

        health_res = await client.get("/api/v1/health")
        assert health_res.status_code == 200
        health_json = health_res.json()
        assert health_json["status"] == "ok"
        assert health_json["database"]["connected"] is True
        assert health_json["database"]["dialect"] == "sqlite"
        assert health_json["llm"]["provider"] == "groq"
        assert isinstance(health_json["llm"]["configured"], bool)
        assert "hindsight" in health_json
        assert health_json["hindsight"]["status"] in {"available", "unavailable", "unconfigured"}


@pytest.mark.asyncio
async def test_platform_overview_lists_ten_planned_modules():
    """Verify Phase 2 overview exposes all 10 modules honestly as planned."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        res = await client.get("/api/v1/platform/overview")
        assert res.status_code == 200
        data = res.json()
        assert len(data["planned_modules"]) == 10
        assert all(mod["status"] == "planned" for mod in data["planned_modules"])


@pytest.mark.asyncio
async def test_isolated_sqlite_database_roundtrip(tmp_path):
    """Verify SQLAlchemy async engine, schema creation, and ORM CRUD on SQLite."""
    db_file = (tmp_path / "test_nidhi.db").as_posix()
    test_engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", future=True)
    try:
        async with test_engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        ok, dialect, detail = await check_db_connection(test_engine)
        assert ok is True
        assert dialect == "sqlite"
        assert detail == "connected"

        session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
        async with session_factory() as session:
            record = SystemBootstrap(
                component="database",
                phase="Phase 2",
                status="ready",
                notes="SQLite roundtrip verified",
            )
            session.add(record)
            await session.commit()

            fetched = await session.scalar(
                select(SystemBootstrap).where(SystemBootstrap.component == "database")
            )
            assert fetched is not None
            assert fetched.phase == "Phase 2"
            assert fetched.status == "ready"
    finally:
        await test_engine.dispose()


def test_settings_database_dialect_and_alembic_url_mapping():
    """Verify SQLite dev and PostgreSQL production URL normalization."""
    sqlite_cfg = Settings(DATABASE_URL="sqlite+aiosqlite:///./nidhi_ai.db")
    assert sqlite_cfg.database_backend == "sqlite"
    assert sqlite_cfg.sync_database_url == "sqlite:///./nidhi_ai.db"

    pg_cfg = Settings(DATABASE_URL="postgresql+asyncpg://nidhi:pass@localhost:5432/nidhi_ai")
    assert pg_cfg.database_backend == "postgresql"
    assert pg_cfg.sync_database_url == "postgresql+psycopg://nidhi:pass@localhost:5432/nidhi_ai"


@pytest.mark.asyncio
async def test_hindsight_service_handles_unreachable_server_gracefully():
    """Verify Hindsight wrapper never crashes or fakes success when server is offline."""
    service = HindsightMemoryService(base_url="http://127.0.0.1:59999", timeout_seconds=0.5)
    assert service.company_bank_id("Acme Corp") == "company-acme-corp"

    health = await service.check_health()
    assert health.configured is True
    assert health.reachable is False
    assert health.status == "unavailable"

    retain_res = await service.retain_company_memory("acme", "Test observation")
    assert retain_res["status"] == "unavailable"

    recall_res = await service.recall_company_memory("acme", "Previous issue")
    assert recall_res["status"] == "unavailable"
    assert recall_res["results"] == []

    reflect_res = await service.reflect_company_memory("acme", "Summarize trends")
    assert reflect_res["status"] == "unavailable"
    assert reflect_res["text"] is None


def test_secret_redaction_filter_masks_keys():
    """Verify log redactor masks Groq keys and Bearer tokens."""
    log_filter = SecretRedactionFilter()
    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Failed auth with key gsk_supersecret12345 and Bearer tok_abc123",
        args=(),
        exc_info=None,
    )
    assert log_filter.filter(record) is True
    assert "gsk_supersecret12345" not in record.msg
    assert "tok_abc123" not in record.msg
    assert "[REDACTED]" in record.msg
