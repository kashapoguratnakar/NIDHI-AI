# NIDHI-AI
AI-powered business intelligence platform using Hindsight persistent memory.
# NIDHI AI

**Discover Hidden Value. Unlock Business Growth.**

NIDHI AI is an enterprise AI agent and business intelligence platform combining a FastAPI backend, deterministic Python financial/operational analysis, Groq LLM reasoning, Hindsight persistent company memory, and a Next.js + TypeScript enterprise interface.

> **Current Status:** Phase 2 (Core Architecture, Database Foundation, Backend & Frontend Scaffolding) complete. Business modules, authentication, live Groq chat, and approval execution will be built sequentially in Phases 3–14.

---

## Project Structure

```text
NIDHI-AI/
├── backend/
│   ├── alembic/                  # Database migrations (SQLite dev + PostgreSQL prod)
│   ├── app/
│   │   ├── api/v1/               # FastAPI v1 endpoints (health, platform overview)
│   │   ├── core/                 # Settings (.env) and secret-redacting logging
│   │   ├── database/             # Async SQLAlchemy engine, session, Base
│   │   ├── memory/               # Hindsight client wrapper (hindsight-client==1.3.2)
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── schemas/              # Pydantic schemas
│   │   ├── tests/                # Pytest test suite
│   │   ├── agent/                # [Phase 4/8] Central AI agent orchestrator
│   │   ├── analytics/            # [Phase 6/9] Deterministic financial & cross-module analytics
│   │   ├── execution/            # [Phase 10] Approval-based execution engine
│   │   ├── integrations/         # [Phase 12] External software connectors
│   │   ├── modules/              # [Phase 6/7/11] 10 business intelligence modules
│   │   └── security/             # [Phase 3] Auth, RBAC, tenant isolation
│   ├── Dockerfile
│   ├── alembic.ini
│   └── pytest.ini
├── frontend/                     # Next.js 15 + React 19 + TypeScript + Tailwind CSS
├── data/sample_data/             # Synthetic datasets (Phase 6+)
├── docs/                         # Setup and architecture documentation
├── scripts/                      # Helper scripts
├── .env.example                  # Safe environment variable template
├── .gitignore
├── docker-compose.yml            # Future PostgreSQL + Hindsight + App stack
└── requirements.txt              # Pinned Python 3.13.7 backend dependencies
```

*(Existing root starter files `app.py`, `agent.py`, `analysis.py`, `memory.py`, `requirements.py`, and `.env` are preserved.)*

---

## Quick Start (Local Development — No Docker Required)

See [docs/setup.md](docs/setup.md) for full instructions.

### 1. Backend (Python 3.13.7 + SQLite)

```powershell
# Activate the virtual environment
.\.venv\Scripts\Activate.ps1

# Run database migrations (creates backend/nidhi_ai.db)
cd backend
alembic upgrade head

# Run automated tests
pytest

# Start FastAPI server (http://localhost:8000)
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Next.js + TypeScript)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` to view live backend, SQLite, Groq config, and Hindsight connectivity status.

---

## Documentation

- [Setup Guide](docs/setup.md)
- [Architecture Overview](docs/architecture.md)
