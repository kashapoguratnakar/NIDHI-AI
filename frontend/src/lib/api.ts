export interface DatabaseStatus {
  connected: boolean;
  dialect: string;
  detail: string;
}

export interface LLMStatus {
  provider: string;
  configured: boolean;
  default_model: string;
}

export interface HindsightStatus {
  configured: boolean;
  reachable: boolean;
  status: string;
  base_url: string;
  api_version: string | null;
  error: string | null;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  tagline: string;
  version: string;
  environment: string;
  database: DatabaseStatus;
  llm: LLMStatus;
  hindsight: HindsightStatus;
}

export interface PlannedModuleInfo {
  id: string;
  name: string;
  status: string;
  phase: string;
}

export interface PlatformOverviewResponse {
  app_name: string;
  tagline: string;
  current_phase: string;
  database_backend: string;
  planned_modules: PlannedModuleInfo[];
}

export type RoleName = "Admin" | "Manager" | "Analyst" | "Viewer";

export interface UserOut {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface WorkspaceSummary {
  company_id: string;
  name: string;
  slug: string;
  industry: string | null;
  role: RoleName;
  membership_id: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserOut;
  workspaces: WorkspaceSummary[];
}

export interface UserMeResponse {
  user: UserOut;
  workspaces: WorkspaceSummary[];
}

export interface WorkspaceDetail {
  id: string;
  name: string;
  slug: string;
  industry: string | null;
  is_active: boolean;
  current_user_role: RoleName;
  created_at: string;
}

export interface WorkspaceMember {
  membership_id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: RoleName;
  is_active: boolean;
  created_at: string;
}

export interface AuditLogEntry {
  id: string;
  company_id: string | null;
  user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details_json: string | null;
  ip_address: string | null;
  created_at: string;
}

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000";

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") {
      return body.detail;
    }
    if (Array.isArray(body?.detail)) {
      return body.detail.map((d: { msg?: string }) => d.msg ?? "Validation error").join(", ");
    }
  } catch {
    // Fallback to HTTP status message
  }
  return `Request failed with HTTP ${res.status}`;
}

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  return res.json();
}

export function fetchPlatformHealth(): Promise<HealthResponse> {
  return apiRequest<HealthResponse>("/api/v1/health");
}

export function fetchPlatformOverview(): Promise<PlatformOverviewResponse> {
  return apiRequest<PlatformOverviewResponse>("/api/v1/platform/overview");
}

export function registerAccount(payload: {
  email: string;
  full_name: string;
  password: string;
  company_name?: string;
  industry?: string;
}): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/api/v1/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginAccount(payload: {
  email: string;
  password: string;
}): Promise<AuthTokenResponse> {
  return apiRequest<AuthTokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchCurrentUser(token: string): Promise<UserMeResponse> {
  return apiRequest<UserMeResponse>("/api/v1/auth/me", {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function createWorkspace(
  token: string,
  payload: { name: string; industry?: string }
): Promise<WorkspaceSummary> {
  return apiRequest<WorkspaceSummary>("/api/v1/workspaces", {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
}

export function fetchWorkspaceDetail(
  token: string,
  companyId: string
): Promise<WorkspaceDetail> {
  return apiRequest<WorkspaceDetail>(`/api/v1/workspaces/${companyId}`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function fetchWorkspaceMembers(
  token: string,
  companyId: string
): Promise<WorkspaceMember[]> {
  return apiRequest<WorkspaceMember[]>(`/api/v1/workspaces/${companyId}/members`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function addWorkspaceMember(
  token: string,
  companyId: string,
  payload: { email: string; role: RoleName }
): Promise<WorkspaceMember> {
  return apiRequest<WorkspaceMember>(`/api/v1/workspaces/${companyId}/members`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: JSON.stringify(payload),
  });
}

export function updateWorkspaceMember(
  token: string,
  companyId: string,
  membershipId: string,
  payload: { role?: RoleName; is_active?: boolean }
): Promise<WorkspaceMember> {
  return apiRequest<WorkspaceMember>(
    `/api/v1/workspaces/${companyId}/members/${membershipId}`,
    {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}` },
      body: JSON.stringify(payload),
    }
  );
}

export function fetchWorkspaceAuditLogs(
  token: string,
  companyId: string
): Promise<AuditLogEntry[]> {
  return apiRequest<AuditLogEntry[]>(`/api/v1/workspaces/${companyId}/audit-logs`, {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export interface LLMModelInfo {
  id: string;
  owned_by: string | null;
  context_window: number | null;
  active: boolean;
  chat_capable: boolean;
}

export interface LLMCatalogResponse {
  provider: string;
  configured: boolean;
  mode: string;
  default_model: string | null;
  models: LLMModelInfo[];
  error: string | null;
}

export interface ConversationSummary {
  id: string;
  company_id: string;
  user_id: string;
  title: string;
  model: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessageRecord {
  id: string;
  conversation_id: string;
  company_id: string;
  role: "user" | "assistant" | "tool";
  content: string;
  model: string | null;
  mode: string;
  tool_calls_json: string | null;
  evidence_json: string | null;
  created_at: string;
}

export interface ConversationDetail {
  conversation: ConversationSummary;
  messages: ChatMessageRecord[];
}

export function fetchLLMCatalog(token: string): Promise<LLMCatalogResponse> {
  return apiRequest<LLMCatalogResponse>("/api/v1/llm/models", {
    headers: { Authorization: `Bearer ${token}` },
  });
}

export function fetchConversations(
  token: string,
  companyId: string
): Promise<ConversationSummary[]> {
  return apiRequest<ConversationSummary[]>(
    `/api/v1/workspaces/${companyId}/conversations`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
}

export function fetchConversationDetail(
  token: string,
  companyId: string,
  conversationId: string
): Promise<ConversationDetail> {
  return apiRequest<ConversationDetail>(
    `/api/v1/workspaces/${companyId}/conversations/${conversationId}`,
    {
      headers: { Authorization: `Bearer ${token}` },
    }
  );
}

export async function deleteConversation(
  token: string,
  companyId: string,
  conversationId: string
): Promise<void> {
  const res = await fetch(
    `${API_BASE_URL}/api/v1/workspaces/${companyId}/conversations/${conversationId}`,
    {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    }
  );
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
}
