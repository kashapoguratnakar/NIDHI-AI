"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  Brain,
  CheckCircle2,
  Cpu,
  Database,
  Layers,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  API_BASE_URL,
  fetchPlatformHealth,
  fetchPlatformOverview,
  type HealthResponse,
  type PlatformOverviewResponse,
} from "@/lib/api";

export default function HomePage() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [overview, setOverview] = useState<PlatformOverviewResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const loadStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [healthData, overviewData] = await Promise.all([
        fetchPlatformHealth(),
        fetchPlatformOverview(),
      ]);
      setHealth(healthData);
      setOverview(overviewData);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Unable to reach NIDHI AI backend.";
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStatus();
  }, [loadStatus]);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 font-bold text-white shadow-sm">
              N
            </div>
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-slate-900">
                NIDHI AI
              </h1>
              <p className="text-xs text-slate-500">
                Discover Hidden Value. Unlock Business Growth.
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2.5">
            <Link
              href="/login"
              className="rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50"
            >
              Sign in
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
            >
              Create Account
            </Link>
            <Link
              href="/workspace"
              className="rounded-lg border border-indigo-200 bg-indigo-50 px-3.5 py-2 text-sm font-medium text-indigo-700 transition hover:bg-indigo-100"
            >
              Workspace
            </Link>
            <Link
              href="/chat"
              className="rounded-lg bg-slate-900 px-3.5 py-2 text-sm font-medium text-white transition hover:bg-slate-800"
            >
              AI Chat
            </Link>
            <button
              type="button"
              onClick={() => void loadStatus()}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Refresh Status
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <span className="inline-flex items-center rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
                {overview?.current_phase ?? "Phase 2: Core Architecture & Database Foundation"}
              </span>
              <h2 className="mt-3 text-2xl font-semibold tracking-tight text-slate-900">
                System Infrastructure &amp; Readiness
              </h2>
              <p className="mt-1 text-sm text-slate-600">
                Live status from <code className="rounded bg-slate-100 px-1.5 py-0.5 text-xs">{API_BASE_URL}</code>.
                No fabricated metrics or mock modules are displayed.
              </p>
            </div>

            {health && (
              <div className="inline-flex items-center gap-2 rounded-full border border-emerald-200 bg-emerald-50 px-4 py-1.5 text-sm font-medium text-emerald-800">
                <CheckCircle2 className="h-4 w-4" />
                Backend: {health.status.toUpperCase()} (v{health.version})
              </div>
            )}
          </div>

          {error && (
            <div
              role="alert"
              className="mt-4 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"
            >
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-700" />
              <div>
                <p className="font-medium">Backend API unreachable</p>
                <p className="mt-0.5 text-amber-800">
                  {error}. Start FastAPI on port 8000 (`uvicorn app.main:app --reload`) to inspect live readiness.
                </p>
              </div>
            </div>
          )}
        </section>

        <section className="grid gap-4 md:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-500">Database</span>
              <Database className="h-5 w-5 text-indigo-600" />
            </div>
            <p className="mt-3 text-xl font-semibold text-slate-900">
              {loading
                ? "Checking..."
                : health?.database.connected
                  ? `Connected (${health.database.dialect})`
                  : "Disconnected"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {health?.database.detail ?? "SQLite for local dev; PostgreSQL ready via Alembic & Docker."}
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-500">Groq LLM Provider</span>
              <Cpu className="h-5 w-5 text-indigo-600" />
            </div>
            <p className="mt-3 text-xl font-semibold text-slate-900">
              {loading
                ? "Checking..."
                : health?.llm.configured
                  ? "API Key Configured"
                  : "Not Configured"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {health?.llm.configured
                ? `Default model: ${health.llm.default_model}`
                : "Set GROQ_API_KEY in .env (scheduled for Phase 4)."}
            </p>
          </div>

          <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-slate-500">Hindsight Memory</span>
              <Brain className="h-5 w-5 text-indigo-600" />
            </div>
            <p className="mt-3 text-xl font-semibold text-slate-900">
              {loading
                ? "Checking..."
                : health?.hindsight.reachable
                  ? `Available (${health.hindsight.api_version ?? "online"})`
                  : "Unavailable (Server Not Running)"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {health?.hindsight.error ??
                `Target: ${health?.hindsight.base_url || "http://localhost:8888"}`}
            </p>
          </div>
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center gap-2">
            <Layers className="h-5 w-5 text-indigo-600" />
            <h3 className="text-lg font-semibold text-slate-900">
              Planned Intelligence Modules
            </h3>
          </div>
          <p className="mt-1 text-sm text-slate-600">
            Modules will be implemented incrementally in Phases 6–11 after authentication, Groq LLM, and Hindsight memory are verified.
          </p>

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {(overview?.planned_modules ?? []).map((mod) => (
              <div
                key={mod.id}
                className="rounded-xl border border-slate-200 bg-slate-50 p-3.5"
              >
                <div className="flex items-center justify-between gap-2">
                  <Activity className="h-4 w-4 text-slate-400" />
                  <span className="rounded bg-slate-200 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                    {mod.phase}
                  </span>
                </div>
                <p className="mt-2 text-sm font-semibold text-slate-900">{mod.name}</p>
                <p className="mt-0.5 text-xs capitalize text-slate-500">Status: {mod.status}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
