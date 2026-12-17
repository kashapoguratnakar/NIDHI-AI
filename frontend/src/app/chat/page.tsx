"use client";

import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Bot,
  Building2,
  Check,
  Copy,
  Database,
  Loader2,
  Menu,
  MessageSquarePlus,
  Send,
  Sparkles,
  Trash2,
  User as UserIcon,
  Wrench,
  X,
} from "lucide-react";
import {
  API_BASE_URL,
  deleteConversation,
  fetchConversationDetail,
  fetchConversations,
  fetchCurrentUser,
  fetchLLMCatalog,
  type ConversationSummary,
  type LLMCatalogResponse,
  type UserOut,
  type WorkspaceSummary,
} from "@/lib/api";
import {
  clearAuthSession,
  getAccessToken,
  getActiveCompanyId,
  saveActiveCompanyId,
} from "@/lib/auth";

interface UIMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  model?: string | null;
  mode?: string;
  toolCalls?: Array<{ name: string; status: string }>;
  evidence?: Array<{ tool: string; output: Record<string, unknown> }>;
}

const STARTER_PROMPTS = [
  "Summarize my company workspace, active members, and my role permissions.",
  "Which NIDHI AI modules are active right now vs planned?",
  "Calculate annualized impact if we recover 4250 USD per month.",
];

export default function ChatPage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserOut | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [activeCompanyId, setActiveCompanyId] = useState<string | null>(null);

  const [catalog, setCatalog] = useState<LLMCatalogResponse | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>("");

  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UIMessage[]>([]);

  const [input, setInput] = useState("");
  const [bootstrapping, setBootstrapping] = useState(true);
  const [streaming, setStreaming] = useState(false);
  const [statusLabel, setStatusLabel] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const bottomRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const loadConversationsForCompany = useCallback(
    async (authToken: string, companyId: string) => {
      const list = await fetchConversations(authToken, companyId);
      setConversations(list);
    },
    []
  );

  const bootstrap = useCallback(async () => {
    const storedToken = getAccessToken();
    if (!storedToken) {
      router.replace("/login");
      return;
    }
    setToken(storedToken);
    setBootstrapping(true);
    setError(null);
    try {
      const [me, llmCatalog] = await Promise.all([
        fetchCurrentUser(storedToken),
        fetchLLMCatalog(storedToken),
      ]);
      setUser(me.user);
      setWorkspaces(me.workspaces);
      setCatalog(llmCatalog);
      if (llmCatalog.default_model) {
        setSelectedModel(llmCatalog.default_model);
      }

      if (me.workspaces.length > 0) {
        const preferred = getActiveCompanyId();
        const chosen =
          me.workspaces.find((w) => w.company_id === preferred) ?? me.workspaces[0];
        setActiveCompanyId(chosen.company_id);
        saveActiveCompanyId(chosen.company_id);
        await loadConversationsForCompany(storedToken, chosen.company_id);
      }
    } catch (err) {
      clearAuthSession();
      setError(err instanceof Error ? err.message : "Authentication required.");
      router.replace("/login");
    } finally {
      setBootstrapping(false);
    }
  }, [loadConversationsForCompany, router]);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  async function handleSelectWorkspace(companyId: string) {
    if (!token || streaming) return;
    setActiveCompanyId(companyId);
    saveActiveCompanyId(companyId);
    setActiveConversationId(null);
    setMessages([]);
    setError(null);
    try {
      await loadConversationsForCompany(token, companyId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load workspace chats.");
    }
  }

  async function handleSelectConversation(convId: string) {
    if (!token || !activeCompanyId || streaming) return;
    setError(null);
    setSidebarOpen(false);
    try {
      const detail = await fetchConversationDetail(token, activeCompanyId, convId);
      setActiveConversationId(convId);
      setMessages(
        detail.messages
          .filter((m) => m.role === "user" || m.role === "assistant")
          .map((m) => ({
            id: m.id,
            role: m.role as "user" | "assistant",
            content: m.content,
            model: m.model,
            mode: m.mode,
            toolCalls: m.tool_calls_json ? JSON.parse(m.tool_calls_json) : undefined,
            evidence: m.evidence_json ? JSON.parse(m.evidence_json) : undefined,
          }))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversation.");
    }
  }

  function handleNewChat() {
    if (streaming) return;
    setActiveConversationId(null);
    setMessages([]);
    setError(null);
    setSidebarOpen(false);
  }

  async function handleDeleteConversation(convId: string) {
    if (!token || !activeCompanyId || streaming) return;
    try {
      await deleteConversation(token, activeCompanyId, convId);
      setConversations((prev) => prev.filter((c) => c.id !== convId));
      if (activeConversationId === convId) {
        setActiveConversationId(null);
        setMessages([]);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete conversation.");
    }
  }

  async function sendPrompt(promptText: string) {
    if (!token || !activeCompanyId || !promptText.trim() || streaming) return;

    const trimmed = promptText.trim();
    const tempUserId = `temp-user-${Date.now()}`;
    const tempAssistantId = `temp-asst-${Date.now()}`;

    setInput("");
    setError(null);
    setStreaming(true);
    setStatusLabel("Connecting to NIDHI AI...");

    setMessages((prev) => [
      ...prev,
      { id: tempUserId, role: "user", content: trimmed },
      {
        id: tempAssistantId,
        role: "assistant",
        content: "",
        toolCalls: [],
        evidence: [],
      },
    ]);

    try {
      const res = await fetch(
        `${API_BASE_URL}/api/v1/workspaces/${activeCompanyId}/chat/stream`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({
            message: trimmed,
            conversation_id: activeConversationId,
            model: selectedModel || undefined,
          }),
        }
      );

      if (!res.ok || !res.body) {
        let msg = `Chat request failed (HTTP ${res.status})`;
        try {
          const errJson = await res.json();
          if (typeof errJson?.detail === "string") msg = errJson.detail;
        } catch {
          // keep fallback
        }
        throw new Error(msg);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let resolvedConvId = activeConversationId;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split("\n\n");
        buffer = frames.pop() ?? "";

        for (const frame of frames) {
          const lines = frame.split("\n");
          let eventName = "message";
          const dataLines: string[] = [];

          for (const line of lines) {
            if (line.startsWith("event:")) {
              eventName = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
              dataLines.push(line.slice(5).trim());
            }
          }
          if (dataLines.length === 0) continue;

          const parsed = JSON.parse(dataLines.join("\n"));

          if (eventName === "meta") {
            resolvedConvId = parsed.conversation_id;
            setActiveConversationId(parsed.conversation_id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, model: parsed.model, mode: parsed.mode }
                  : m
              )
            );
          } else if (eventName === "status") {
            setStatusLabel(parsed.label ?? parsed.step ?? "Processing...");
          } else if (eventName === "tool_call") {
            setStatusLabel(`Running tool: ${parsed.name}...`);
          } else if (eventName === "tool_result") {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      toolCalls: [
                        ...(m.toolCalls ?? []),
                        { name: parsed.name, status: "completed" },
                      ],
                      evidence: [
                        ...(m.evidence ?? []),
                        { tool: parsed.name, output: parsed.output },
                      ],
                    }
                  : m
              )
            );
          } else if (eventName === "delta") {
            const deltaText = String(parsed.content ?? "");
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? { ...m, content: m.content + deltaText }
                  : m
              )
            );
          } else if (eventName === "error") {
            throw new Error(parsed.message ?? "LLM streaming error.");
          } else if (eventName === "done") {
            resolvedConvId = parsed.conversation_id;
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAssistantId
                  ? {
                      ...m,
                      id: parsed.assistant_message_id ?? m.id,
                      model: parsed.model,
                      mode: parsed.mode,
                      toolCalls: parsed.tool_calls ?? m.toolCalls,
                      evidence: parsed.evidence ?? m.evidence,
                    }
                  : m
              )
            );
          }
        }
      }

      if (resolvedConvId) {
        await loadConversationsForCompany(token, activeCompanyId);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Failed to get AI response.";
      setError(msg);
      setMessages((prev) =>
        prev.filter((m) => !(m.id === tempAssistantId && !m.content))
      );
    } finally {
      setStreaming(false);
      setStatusLabel(null);
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void sendPrompt(input);
  }

  async function handleCopy(id: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 1800);
    } catch {
      // ignore clipboard errors
    }
  }

  const activeWorkspace = workspaces.find((w) => w.company_id === activeCompanyId) ?? null;

  if (bootstrapping) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-indigo-600" />
        Loading NIDHI AI workspace...
      </div>
    );
  }

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50 text-slate-900">
      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-30 flex w-72 flex-col border-r border-slate-200 bg-white transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3.5">
          <Link href="/workspace" className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
              N
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">NIDHI AI</p>
              <p className="text-[11px] text-slate-500">Central Intelligence</p>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setSidebarOpen(false)}
            className="rounded-md p-1 text-slate-500 hover:bg-slate-100 lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-3 border-b border-slate-200 p-3">
          {workspaces.length > 0 ? (
            <div>
              <label className="mb-1 flex items-center gap-1.5 text-[11px] font-medium uppercase tracking-wide text-slate-500">
                <Building2 className="h-3.5 w-3.5" />
                Company Workspace
              </label>
              <select
                value={activeCompanyId ?? ""}
                onChange={(e) => void handleSelectWorkspace(e.target.value)}
                disabled={streaming}
                className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
              >
                {workspaces.map((ws) => (
                  <option key={ws.company_id} value={ws.company_id}>
                    {ws.name} ({ws.role})
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <Link
              href="/workspace"
              className="block rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs font-medium text-amber-900"
            >
              Create a company workspace first →
            </Link>
          )}

          <button
            type="button"
            onClick={handleNewChat}
            disabled={streaming || !activeCompanyId}
            className="flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50"
          >
            <MessageSquarePlus className="h-4 w-4" />
            New Chat
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-3">
          <p className="mb-2 px-1 text-[11px] font-medium uppercase tracking-wide text-slate-400">
            Conversation History
          </p>
          {conversations.length === 0 ? (
            <p className="px-2 py-4 text-xs text-slate-500">
              No saved conversations in this workspace yet.
            </p>
          ) : (
            <div className="space-y-1">
              {conversations.map((conv) => {
                const isActive = conv.id === activeConversationId;
                return (
                  <div
                    key={conv.id}
                    className={`group flex items-center justify-between rounded-lg px-2.5 py-2 text-xs transition ${
                      isActive
                        ? "bg-indigo-50 font-semibold text-indigo-950"
                        : "text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => void handleSelectConversation(conv.id)}
                      className="flex-1 truncate text-left"
                      title={conv.title}
                    >
                      {conv.title}
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDeleteConversation(conv.id)}
                      className="ml-2 rounded p-1 text-slate-400 opacity-0 transition hover:bg-rose-50 hover:text-rose-600 group-hover:opacity-100"
                      aria-label={`Delete ${conv.title}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="border-t border-slate-200 p-3 text-xs text-slate-600">
          <div className="flex items-center justify-between">
            <span className="truncate font-medium">{user?.full_name}</span>
            <Link href="/workspace" className="text-indigo-600 hover:underline">
              Workspace
            </Link>
          </div>
        </div>
      </aside>

      {/* Main Chat Pane */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 lg:hidden"
              aria-label="Open sidebar"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div>
              <h1 className="text-sm font-semibold text-slate-900">
                {activeWorkspace ? `${activeWorkspace.name} — Central AI Agent` : "NIDHI AI Chat"}
              </h1>
              <p className="text-xs text-slate-500">
                Tenant-isolated • Deterministic tool calculations • Zero fabricated metrics
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {catalog?.configured && catalog.models.length > 0 ? (
              <select
                aria-label="Select Groq model"
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
                disabled={streaming}
                className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
              >
                {catalog.models.map((m) => (
                  <option key={m.id} value={m.id}>
                    Groq: {m.id}
                  </option>
                ))}
              </select>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-200 bg-amber-50 px-3 py-1 text-xs font-medium text-amber-800">
                <Sparkles className="h-3.5 w-3.5" />
                {catalog?.configured ? "Groq Unavailable" : "Mock Mode (No GROQ_API_KEY)"}
              </span>
            )}
          </div>
        </header>

        {error && (
          <div role="alert" className="mx-4 mt-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-800">
            {error}
          </div>
        )}

        <main className="flex-1 overflow-y-auto px-4 py-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {messages.length === 0 ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-8 text-center shadow-sm">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
                  <Bot className="h-6 w-6" />
                </div>
                <h2 className="mt-4 text-lg font-semibold text-slate-900">
                  Ask NIDHI AI about your company
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  Discover Hidden Value. Unlock Business Growth. Every query is scoped to{" "}
                  <span className="font-medium text-slate-900">
                    {activeWorkspace?.name ?? "your workspace"}
                  </span>
                  .
                </p>

                <div className="mt-6 grid gap-2.5 text-left sm:grid-cols-3">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      disabled={!activeCompanyId || streaming}
                      onClick={() => void sendPrompt(prompt)}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50/40 disabled:opacity-50"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div
                  key={msg.id}
                  className={`flex gap-3 ${msg.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  {msg.role === "assistant" && (
                    <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-indigo-600 text-white">
                      <Bot className="h-4 w-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm ${
                      msg.role === "user"
                        ? "bg-indigo-600 text-white"
                        : "border border-slate-200 bg-white text-slate-800 shadow-sm"
                    }`}
                  >
                    {msg.role === "assistant" && (msg.toolCalls?.length ?? 0) > 0 && (
                      <div className="mb-2.5 flex flex-wrap gap-1.5">
                        {msg.toolCalls?.map((tc, idx) => (
                          <span
                            key={`${tc.name}-${idx}`}
                            className="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-0.5 text-[11px] font-medium text-indigo-700"
                          >
                            <Wrench className="h-3 w-3" />
                            {tc.name}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="whitespace-pre-wrap leading-relaxed">
                      {msg.content || (streaming ? "Thinking..." : "")}
                    </div>

                    {msg.role === "assistant" && msg.content && (
                      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2 text-[11px] text-slate-500">
                        <span>
                          {msg.mode === "mock" ? "Mock Mode" : "Groq"} •{" "}
                          {msg.model ?? "default"}
                        </span>

                        <button
                          type="button"
                          onClick={() => void handleCopy(msg.id, msg.content)}
                          className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
                        >
                          {copiedId === msg.id ? (
                            <>
                              <Check className="h-3 w-3 text-emerald-600" />
                              Copied
                            </>
                          ) : (
                            <>
                              <Copy className="h-3 w-3" />
                              Copy
                            </>
                          )}
                        </button>
                      </div>
                    )}

                    {msg.role === "assistant" && (msg.evidence?.length ?? 0) > 0 && (
                      <details className="mt-2 rounded-lg border border-slate-200 bg-slate-50 p-2 text-xs">
                        <summary className="flex cursor-pointer items-center gap-1.5 font-medium text-slate-700">
                          <Database className="h-3.5 w-3.5 text-indigo-600" />
                          Verified Tool Evidence ({msg.evidence?.length})
                        </summary>
                        <pre className="mt-2 overflow-x-auto text-[11px] text-slate-700">
                          {JSON.stringify(msg.evidence, null, 2)}
                        </pre>
                      </details>
                    )}
                  </div>

                  {msg.role === "user" && (
                    <div className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-white">
                      <UserIcon className="h-4 w-4" />
                    </div>
                  )}
                </div>
              ))
            )}

            {streaming && statusLabel && (
              <div className="flex items-center gap-2 text-xs text-slate-500">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-indigo-600" />
                <span>{statusLabel}</span>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        </main>

        <footer className="border-t border-slate-200 bg-white px-4 py-3">
          <form onSubmit={handleSubmit} className="mx-auto flex max-w-3xl gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              disabled={!activeCompanyId || streaming}
              placeholder={
                activeCompanyId
                  ? "Ask NIDHI AI a business question..."
                  : "Create or join a workspace first..."
              }
              className="flex-1 rounded-xl border border-slate-300 px-4 py-2.5 text-sm text-slate-900 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 disabled:bg-slate-100"
            />
            <button
              type="submit"
              disabled={!activeCompanyId || streaming || !input.trim()}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:opacity-50"
            >
              {streaming ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Send className="h-4 w-4" />
              )}
              <span className="hidden sm:inline">Send</span>
            </button>
          </form>
        </footer>
      </div>
    </div>
  );
}
