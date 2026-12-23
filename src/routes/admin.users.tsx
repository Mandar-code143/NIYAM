import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Shield, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { AppShell } from "@/components/layout/AppShell";
import { createUserAccount, listUsers, updateUserAccount } from "@/lib/api";

export const Route = createFileRoute("/admin/users")({
  head: () => ({
    meta: [{ title: "User Management — NIYAM Statutory Workstation" }],
  }),
  component: AdminUsersPage,
});

function AdminUsersPage() {
  const auth = useAuth();
  const queryClient = useQueryClient();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"associate" | "administrator">("associate");
  const [formMsg, setFormMsg] = useState<string | null>(null);

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: ({ signal }) => listUsers(signal),
    enabled: auth.user?.role === "administrator",
    retry: false,
  });

  const createMutation = useMutation({
    mutationFn: () => createUserAccount({ username, email, full_name: fullName, password, role }),
    onSuccess: async () => {
      setUsername("");
      setEmail("");
      setFullName("");
      setPassword("");
      setFormMsg("Account created.");
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
    onError: (err) => {
      setFormMsg(err instanceof Error ? err.message : "Failed to create account.");
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (vars: { id: string; is_active: boolean }) =>
      updateUserAccount(vars.id, { is_active: vars.is_active }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["admin-users"] });
    },
  });

  function handleCreate(e: FormEvent) {
    e.preventDefault();
    setFormMsg(null);
    createMutation.mutate();
  }

  return (
    <AppShell title="Users" breadcrumb="Administration" requireAdmin={true}>
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Role-Based Access Control
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Associate &amp; Administrator Accounts
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Create associate credentials, manage active status, and enforce per-user isolation for
            matters, threads, and uploaded sources.
          </p>
        </div>

        <section className="rounded-sm border border-border bg-card p-5">
          <div className="flex items-center gap-2 border-b border-border pb-3">
            <UserPlus className="h-4 w-4 text-primary" />
            <h2 className="font-serif text-lg font-medium text-foreground">Create User Account</h2>
          </div>

          <form onSubmit={handleCreate} className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <input
              type="text"
              required
              placeholder="Username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="h-9 rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
            <input
              type="email"
              required
              placeholder="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="h-9 rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
            <input
              type="text"
              required
              placeholder="Full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="h-9 rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
            <input
              type="password"
              required
              minLength={10}
              placeholder="Temp password (10+ chars)"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="h-9 rounded-sm border border-border-strong bg-background px-3 text-xs"
            />
            <div className="flex gap-2">
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as "associate" | "administrator")}
                className="h-9 flex-1 rounded-sm border border-border-strong bg-background px-2 text-xs"
              >
                <option value="associate">Associate</option>
                <option value="administrator">Administrator</option>
              </select>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="h-9 rounded-sm bg-primary px-3 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              >
                Add
              </button>
            </div>
          </form>

          {formMsg && <p className="mt-2 font-mono text-xs text-primary">{formMsg}</p>}
        </section>

        <section className="rounded-sm border border-border bg-card p-5">
          <div className="flex items-center gap-2 border-b border-border pb-3">
            <Shield className="h-4 w-4 text-primary" />
            <h2 className="font-serif text-lg font-medium text-foreground">
              Registered Accounts ({usersQuery.data?.length ?? 0})
            </h2>
          </div>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead className="bg-muted/80 font-mono text-[10px] text-muted-foreground uppercase">
                <tr>
                  <th className="border-b border-border px-3 py-2">Username</th>
                  <th className="border-b border-border px-3 py-2">Full Name</th>
                  <th className="border-b border-border px-3 py-2">Email</th>
                  <th className="border-b border-border px-3 py-2">Role</th>
                  <th className="border-b border-border px-3 py-2">Status</th>
                  <th className="border-b border-border px-3 py-2">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {(usersQuery.data ?? []).map((u) => (
                  <tr key={u.id}>
                    <td className="px-3 py-2 font-mono font-semibold text-foreground">
                      {u.username}
                    </td>
                    <td className="px-3 py-2 text-foreground">{u.full_name}</td>
                    <td className="px-3 py-2 font-mono text-muted-foreground">{u.email}</td>
                    <td className="px-3 py-2 font-mono uppercase">{u.role}</td>
                    <td className="px-3 py-2 font-mono">
                      {u.is_active ? (
                        <span className="text-success">active</span>
                      ) : (
                        <span className="text-destructive">disabled</span>
                      )}
                    </td>
                    <td className="px-3 py-2">
                      {u.id === auth.user?.id ? (
                        <span className="font-mono text-[10px] text-muted-foreground">
                          Current user
                        </span>
                      ) : (
                        <button
                          type="button"
                          disabled={toggleMutation.isPending}
                          onClick={() =>
                            toggleMutation.mutate({ id: u.id, is_active: !u.is_active })
                          }
                          className="rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-foreground hover:bg-muted"
                        >
                          {u.is_active ? "Disable" : "Enable"}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
