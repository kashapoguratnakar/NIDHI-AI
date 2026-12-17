const TOKEN_KEY = "nidhi_ai_access_token";
const ACTIVE_WORKSPACE_KEY = "nidhi_ai_active_company_id";

export function saveAccessToken(token: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(TOKEN_KEY, token);
  }
}

export function getAccessToken(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(TOKEN_KEY);
}

export function clearAuthSession(): void {
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(TOKEN_KEY);
    window.localStorage.removeItem(ACTIVE_WORKSPACE_KEY);
  }
}

export function saveActiveCompanyId(companyId: string): void {
  if (typeof window !== "undefined") {
    window.localStorage.setItem(ACTIVE_WORKSPACE_KEY, companyId);
  }
}

export function getActiveCompanyId(): string | null {
  if (typeof window === "undefined") {
    return null;
  }
  return window.localStorage.getItem(ACTIVE_WORKSPACE_KEY);
}
