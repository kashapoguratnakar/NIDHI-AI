# NIDHI AI — System Architecture (Phase 2 Foundation)

## Core Design Principles

1. **Separation of Concerns**:
   - **LLM Reasoning (Groq)** is separated from **Deterministic Python Calculations**, **Authoritative Relational Data (SQLAlchemy)**, and **Persistent Organizational Memory (Hindsight)**.
   - The LLM never performs authoritative financial math, bypasses approvals, or accesses cross-company data.
2. **Database Portability (SQLite Dev → PostgreSQL Prod)**:
   - SQLAlchemy 2.0 async models use consistent naming conventions (`NAMING_CONVENTION`) and Alembic `render_as_batch` support for SQLite, allowing identical migrations to run on PostgreSQL (`postgresql+psycopg` / `postgresql+asyncpg`).
3. **Honest Service Readiness**:
   - `HindsightMemoryService` wraps `hindsight-client==1.3.2` (`aretain`, `arecall`, `areflect`, `aget_version`), isolates tenants via `company-<id>` bank IDs, and reports explicit `unavailable` status whenever no Hindsight server is reachable.
4. **Secret Safety**:
   - Credentials are loaded solely from `.env` / environment variables via `pydantic-settings` and masked in logs by `SecretRedactionFilter`.

---

## Phased Build Roadmap

- **Phase 2 (Complete):** Project structure, Python 3.13.7 `.venv`, FastAPI core, SQLite + Alembic, PostgreSQL/Docker templates, Hindsight client wrapper, Next.js + TypeScript frontend, tests & docs.
- **Phase 3:** Authentication, RBAC, company workspaces, tenant isolation.
- **Phase 4:** Groq LLM service, dynamic model verification, streaming & tool-calling chat.
- **Phase 5:** Live Hindsight server setup & Retain/Recall/Reflect verification.
- **Phase 6–11:** 10 business modules, synthetic datasets, central agent orchestrator, cross-module intelligence, and approval-based execution engine.
- **Phase 12–14:** External integrations, security/E2E testing, and production deployment.
