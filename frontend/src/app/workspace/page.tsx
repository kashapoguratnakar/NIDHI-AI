"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Building2,
  ClipboardList,
  LogOut,
  Plus,
  Shield,
  UserPlus,
  Users,
} from "lucide-react";
import {
  addWorkspaceMember,
  createWorkspace,
  fetchCurrentUser,
  fetchWorkspaceAuditLogs,
  fetchWorkspaceDetail,
  fetchWorkspaceMembers,
  updateWorkspaceMember,
  type AuditLogEntry,
  type RoleName,
  type UserOut,
  type WorkspaceDetail,
  type WorkspaceMember,
  type WorkspaceSummary,
} from "@/lib/api";
import {
  clearAuthSession,
  getAccessToken,
  getActiveCompanyId,
  saveActiveCompanyId,
} from "@/lib/auth";

const ROLES: RoleName[] = ["Admin", "Manager", "Analyst", "Viewer"];

export default function WorkspacePage() {
  const router = useRouter();
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserOut | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [activeCompanyId, setActiveCompanyId] = useState<string | null>(null);
  const [detail, setDetail] = useState<WorkspaceDetail | null>(null);
  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [newCompanyName, setNewCompanyName] = useState("");
  const [newIndustry, setNewIndustry] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<RoleName>("Analyst");

  const loadWorkspaceData = useCallback(
    async (authToken: string, companyId: string) => {
      const [wsDetail, wsMembers] = await Promise.all([
        fetchWorkspaceDetail(authToken, companyId),
        fetchWorkspaceMembers(authToken, companyId),
      ]);
      setDetail(wsDetail);
      setMembers(wsMembers);

      if (wsDetail.current_user_role === "Admin" || wsDetail.current_user_role === "Manager") {
        const logs = await fetchWorkspaceAuditLogs(authToken, companyId);
        setAuditLogs(logs);
      } else {
        setAuditLogs([]);
      }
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
    setLoading(true);
    setError(null);
    try {
      const me = await fetchCurrentUser(storedToken);
      setUser(me.user);
      setWorkspaces(me.workspaces);

      if (me.workspaces.length > 0) {
        const preferredId = getActiveCompanyId();
        const selected =
          me.workspaces.find((w) => w.company_id === preferredId) ?? me.workspaces[0];
        setActiveCompanyId(selected.company_id);
        saveActiveCompanyId(selected.company_id);
        await loadWorkspaceData(storedToken, selected.company_id);
      } else {
        setActiveCompanyId(null);
        setDetail(null);
        setMembers([]);
        setAuditLogs([]);
      }
    } catch (err) {
      clearAuthSession();
      setError(err instanceof Error ? err.message : "Session expired.");
      router.replace("/login");
    } finally {
      setLoading(false);
    }
  }, [loadWorkspaceData, router]);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);

  async function handleSelectWorkspace(companyId: string) {
    if (!token) return;
    setError(null);
    setNotice(null);
    setActiveCompanyId(companyId);
    saveActiveCompanyId(companyId);
    try {
      await loadWorkspaceData(token, companyId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to switch workspace.");
    }
  }

  async function handleCreateWorkspace(event: FormEvent) {
    event.preventDefault();
    if (!token || !newCompanyName.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const created = await createWorkspace(token, {
        name: newCompanyName.trim(),
        industry: newIndustry.trim() || undefined,
      });
      const updated = [...workspaces, created];
      setWorkspaces(updated);
      setNewCompanyName("");
      setNewIndustry("");
      setNotice(`Workspace "${created.name}" created (Role: Admin).`);
      await handleSelectWorkspace(created.company_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create workspace.");
    }
  }

  async function handleAddMember(event: FormEvent) {
    event.preventDefault();
    if (!token || !activeCompanyId || !inviteEmail.trim()) return;
    setError(null);
    setNotice(null);
    try {
      const added = await addWorkspaceMember(token, activeCompanyId, {
        email: inviteEmail.trim(),
        role: inviteRole,
      });
      setInviteEmail("");
      setNotice(`Added ${added.email} as ${added.role}.`);
      await loadWorkspaceData(token, activeCompanyId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to add member.");
    }
  }

  async function handleRoleChange(membershipId: string, role: RoleName) {
    if (!token || !activeCompanyId) return;
    setError(null);
    setNotice(null);
    try {
      const updated = await updateWorkspaceMember(token, activeCompanyId, membershipId, {
        role,
      });
      setNotice(`Updated ${updated.email} to ${updated.role}.`);
      await loadWorkspaceData(token, activeCompanyId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to update member role.");
    }
  }

  function handleLogout() {
    clearAuthSession();
    router.push("/login");
  }

  const canInvite = detail?.current_user_role === "Admin" || detail?.current_user_role === "Manager";
  const isAdmin = detail?.current_user_role === "Admin";

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-600">
        Loading workspace session...
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-4">
            <Link href="/" className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 font-bold text-white">
                N
              </div>
              <span className="font-semibold text-slate-900">NIDHI AI</span>
            </Link>
            <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700">
              Company Workspaces
            </span>
            <Link
              href="/chat"
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-indigo-700"
            >
              Open NIDHI AI Chat →
            </Link>
          </div>

          <div className="flex items-center gap-4">
            {user && (
              <div className="text-right text-xs">
                <p className="font-semibold text-slate-900">{user.full_name}</p>
                <p className="text-slate-500">{user.email}</p>
              </div>
            )}
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              <LogOut className="h-4 w-4" />
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl space-y-6 px-6 py-8">
        {error && (
          <div role="alert" className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {notice}
          </div>
        )}

        <section className="grid gap-6 lg:grid-cols-3">
          <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex items-center gap-2">
              <Building2 className="h-5 w-5 text-indigo-600" />
              <h2 className="text-base font-semibold text-slate-900">Your Workspaces</h2>
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Strictly tenant-isolated. You only see companies you belong to.
            </p>

            <div className="mt-4 space-y-2">
              {workspaces.length === 0 ? (
                <p className="rounded-lg border border-dashed border-slate-300 p-3 text-xs text-slate-500">
                  No workspaces yet. Create your first company workspace below.
                </p>
              ) : (
                workspaces.map((ws) => {
                  const selected = ws.company_id === activeCompanyId;
                  return (
                    <button
                      key={ws.company_id}
                      type="button"
                      onClick={() => void handleSelectWorkspace(ws.company_id)}
                      className={`flex w-full items-center justify-between rounded-xl border px-3.5 py-2.5 text-left transition ${
                        selected
                          ? "border-indigo-600 bg-indigo-50/70 text-indigo-950"
                          : "border-slate-200 bg-white hover:bg-slate-50"
                      }`}
                    >
                      <div>
                        <p className="text-sm font-semibold">{ws.name}</p>
                        <p className="text-xs text-slate-500">{ws.industry ?? ws.slug}</p>
                      </div>
                      <span className="rounded-full bg-slate-200 px-2.5 py-0.5 text-xs font-medium text-slate-800">
                        {ws.role}
                      </span>
                    </button>
                  );
                })
              )}
            </div>

            <form onSubmit={handleCreateWorkspace} className="mt-6 space-y-3 border-t border-slate-200 pt-5">
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-800">
                <Plus className="h-4 w-4 text-indigo-600" />
                Create Company Workspace
              </h3>
              <input
                type="text"
                required
                minLength={2}
                value={newCompanyName}
                onChange={(e) => setNewCompanyName(e.target.value)}
                placeholder="Company name"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
              <input
                type="text"
                value={newIndustry}
                onChange={(e) => setNewIndustry(e.target.value)}
                placeholder="Industry (optional)"
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="submit"
                className="w-full rounded-lg bg-indigo-600 px-3.5 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
              >
                Create Workspace
              </button>
            </form>
          </div>

          <div className="space-y-6 lg:col-span-2">
            {detail ? (
              <>
                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
                        Active Tenant Workspace
                      </p>
                      <h2 className="mt-1 text-xl font-semibold text-slate-900">
                        {detail.name}
                      </h2>
                      <p className="mt-0.5 text-xs text-slate-500">
                        ID: <code>{detail.id}</code> • Slug: <code>{detail.slug}</code>
                        {detail.industry ? ` • ${detail.industry}` : ""}
                      </p>
                    </div>
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-indigo-100 px-3 py-1 text-xs font-semibold text-indigo-800">
                      <Shield className="h-3.5 w-3.5" />
                      Your Role: {detail.current_user_role}
                    </span>
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Users className="h-5 w-5 text-indigo-600" />
                      <h3 className="text-base font-semibold text-slate-900">
                        Members &amp; Role-Based Access Control
                      </h3>
                    </div>
                  </div>

                  {canInvite && (
                    <form onSubmit={handleAddMember} className="mt-4 flex flex-wrap gap-2">
                      <input
                        type="email"
                        required
                        value={inviteEmail}
                        onChange={(e) => setInviteEmail(e.target.value)}
                        placeholder="Registered user email"
                        className="min-w-[220px] flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                      />
                      <select
                        value={inviteRole}
                        onChange={(e) => setInviteRole(e.target.value as RoleName)}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                      >
                        {ROLES.filter((r) => isAdmin || r !== "Admin").map((role) => (
                          <option key={role} value={role}>
                            {role}
                          </option>
                        ))}
                      </select>
                      <button
                        type="submit"
                        className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800"
                      >
                        <UserPlus className="h-4 w-4" />
                        Add Member
                      </button>
                    </form>
                  )}

                  <div className="mt-4 overflow-x-auto">
                    <table className="w-full text-left text-sm">
                      <thead>
                        <tr className="border-b border-slate-200 text-xs text-slate-500">
                          <th className="py-2 pr-4 font-medium">User</th>
                          <th className="py-2 pr-4 font-medium">Email</th>
                          <th className="py-2 pr-4 font-medium">Role</th>
                          <th className="py-2 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {members.map((member) => (
                          <tr key={member.membership_id}>
                            <td className="py-2.5 pr-4 font-medium text-slate-900">
                              {member.full_name}
                            </td>
                            <td className="py-2.5 pr-4 text-slate-600">{member.email}</td>
                            <td className="py-2.5 pr-4">
                              {isAdmin ? (
                                <select
                                  aria-label={`Role for ${member.email}`}
                                  value={member.role}
                                  onChange={(e) =>
                                    void handleRoleChange(
                                      member.membership_id,
                                      e.target.value as RoleName
                                    )
                                  }
                                  className="rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium"
                                >
                                  {ROLES.map((r) => (
                                    <option key={r} value={r}>
                                      {r}
                                    </option>
                                  ))}
                                </select>
                              ) : (
                                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-800">
                                  {member.role}
                                </span>
                              )}
                            </td>
                            <td className="py-2.5 text-xs text-emerald-700">
                              {member.is_active ? "Active" : "Inactive"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
                  <div className="flex items-center gap-2">
                    <ClipboardList className="h-5 w-5 text-indigo-600" />
                    <h3 className="text-base font-semibold text-slate-900">
                      Company Audit Logs
                    </h3>
                  </div>

                  {canInvite ? (
                    <div className="mt-4 space-y-2">
                      {auditLogs.length === 0 ? (
                        <p className="text-xs text-slate-500">No workspace audit entries yet.</p>
                      ) : (
                        auditLogs.map((log) => (
                          <div
                            key={log.id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs"
                          >
                            <div>
                              <span className="font-semibold text-slate-900">{log.action}</span>
                              <span className="ml-2 text-slate-600">
                                ({log.resource_type}
                                {log.resource_id ? `: ${log.resource_id}` : ""})
                              </span>
                            </div>
                            <span className="text-slate-500">
                              {new Date(log.created_at).toLocaleString()}
                            </span>
                          </div>
                        ))
                      )}
                    </div>
                  ) : (
                    <p className="mt-2 text-xs text-slate-500">
                      Audit logs are restricted to Admin and Manager roles.
                    </p>
                  )}
                </div>
              </>
            ) : (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-8 text-center text-sm text-slate-600">
                Select or create a company workspace on the left to manage members and audit logs.
              </div>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}
