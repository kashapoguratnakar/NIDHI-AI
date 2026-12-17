# NIDHI AI — Local & Deployment Setup Guide

## Prerequisites

- **Python 3.13.7** (used in `.venv` at the project root)
- **Node.js v22+** and **npm** (verified on Node `v26.13.1` / npm `11.20.0`)
- **Optional (for future phases / production):**
  - `GROQ_API_KEY` from [Groq Console](https://console.groq.com/keys)
  - Hindsight Server (`hindsight-api` or Docker container) for live persistent memory
  - Docker Desktop / PostgreSQL 16 (`pgvector/pgvector:pg16`) for containerized deployment

---

## Environment Configuration

1. Copy `.env.example` to `.env` (or update your existing `.env`):
   - `DATABASE_URL` defaults to SQLite (`sqlite+aiosqlite:///.../backend/nidhi_ai.db`), so no database server is required locally.
   - Leave `GROQ_API_KEY` blank until Phase 4 or set your key locally in `.env`. Never commit `.env`.
   - `HINDSIGHT_API_URL` defaults to `http://localhost:8888`. If Hindsight is not running, the backend detects this cleanly and reports `unavailable` without crashing.

---

## Running Backend Tests & API Locally

From the repository root:

```powershell
# 1. Run Alembic migrations against SQLite
Push-Location backend
..\.venv\Scripts\alembic.exe upgrade head
Pop-Location

# 2. Run pytest suite
Push-Location backend
..\.venv\Scripts\pytest.exe -v
Pop-Location

# 3. Start FastAPI development server
Push-Location backend
..\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
Pop-Location
```

API docs are served at `http://127.0.0.1:8000/docs` and health status at `http://127.0.0.1:8000/api/v1/health`.

---

## Running the Frontend Locally

```powershell
cd frontend
npm install
npm run build
npm run dev
```

Frontend runs at `http://localhost:3000`. To point at a custom backend URL, set `NEXT_PUBLIC_API_URL` in `frontend/.env.local`.

---

## Future PostgreSQL + Docker Deployment

When Docker Desktop is installed:

```powershell
docker compose up --build
```

This starts:
- `postgres` (`pgvector/pgvector:pg16`) on port `5432`
- `hindsight` (`ghcr.io/vectorize-io/hindsight:latest`) on ports `8888` / `9999`
- `backend` (FastAPI) on port `8000`
- `frontend` (Next.js) on port `3000`
