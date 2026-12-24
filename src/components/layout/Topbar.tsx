import { ChevronRight, KeyRound, LogOut, Menu, RefreshCw, Shield, User } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { changePassword, type HealthResponse } from "@/lib/api";
import { cn } from "@/lib/utils";

interface TopbarProps {
  title: string;
  breadcrumb: string;
  health: HealthResponse | undefined;
  isOffline: boolean;
  isLoading: boolean;
  onRefreshHealth: () => void;
  onOpenMobileMenu: () => void;
}

export function Topbar({
  title,
  breadcrumb,
  health,
  isOffline,
  isLoading,
  onRefreshHealth,
  onOpenMobileMenu,
}: TopbarProps) {
  const auth = useAuth();
  const connected = Boolean(health?.database_connected) && !isOffline;
  const llmReady = Boolean(health?.llm_configured ?? health?.gemini_configured);
  const llmLabel =
    health?.llm_provider && health.llm_provider !== "gemini"
      ? llmReady
        ? `${health.llm_provider} ready`
        : `${health.llm_provider} unset`
      : llmReady
        ? "Gemini ready"
        : "Gemini key unset";

  const [pwModalOpen, setPwModalOpen] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [pwStatus, setPwStatus] = useState<{ type: "ok" | "err"; text: string } | null>(null);
  const [pwBusy, setPwBusy] = useState(false);

  async function handlePasswordSubmit(e: FormEvent) {
    e.preventDefault();
    setPwBusy(true);
    setPwStatus(null);
    try {
      await changePassword({ current_password: currentPassword, new_password: newPassword });
      setPwStatus({ type: "ok", text: "Password updated cleanly." });
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      setPwStatus({
        type: "err",
        text: err instanceof Error ? err.message : "Password change failed.",
      });
    } finally {
      setPwBusy(false);
    }
  }

  return (
    <>
      <header className="sticky top-0 z-30 flex flex-wrap items-center justify-between gap-3 border-b border-border bg-card/95 px-4 py-3 backdrop-blur-xs lg:px-8">
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            className="inline-flex h-8 w-8 items-center justify-center rounded-sm border border-border bg-background text-foreground hover:bg-muted lg:hidden"
            aria-label="Open navigation"
          >
            <Menu className="h-4 w-4" />
          </button>

          <div className="flex items-center gap-2 text-sm">
            <span className="font-mono text-xs tracking-wider text-muted-foreground uppercase">
              NIYAM
            </span>
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground/70" />
            <span className="font-mono text-xs text-muted-foreground">{breadcrumb}</span>
            <ChevronRight className="hidden h-3.5 w-3.5 text-muted-foreground/70 sm:inline" />
            <span className="hidden font-medium text-foreground sm:inline">{title}</span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          {connected && health ? (
            <>
              <div className="hidden items-center gap-2 rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-muted-foreground md:flex">
                <span>{health.document_count} docs</span>
                <span aria-hidden="true">·</span>
                <span>{health.section_count} provisions</span>
                <span aria-hidden="true">·</span>
                <span>{health.chunk_count} chunks</span>
              </div>

              <span
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-sm border px-2.5 py-1 font-mono text-[11px]",
                  llmReady
                    ? "border-primary/25 bg-accent text-accent-foreground"
                    : "border-warning/30 bg-gold-soft text-warning",
                )}
              >
                <span
                  className={cn("h-1.5 w-1.5 rounded-full", llmReady ? "bg-success" : "bg-warning")}
                />
                {llmLabel}
              </span>
            </>
          ) : (
            <div className="hidden rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-muted-foreground md:block">
              Corpus unavailable
            </div>
          )}

          <div
            className={cn(
              "inline-flex items-center gap-1.5 rounded-sm border px-2.5 py-1 font-mono text-[11px]",
              isLoading
                ? "border-border bg-background text-muted-foreground"
                : connected
                  ? "border-success/25 bg-accent text-success"
                  : "border-destructive/30 bg-destructive/10 text-destructive",
            )}
          >
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                isLoading ? "bg-muted-foreground" : connected ? "bg-success" : "bg-destructive",
              )}
            />
            {isLoading ? "Checking backend" : connected ? "Backend connected" : "Backend offline"}
          </div>

          <button
            type="button"
            onClick={onRefreshHealth}
            className="inline-flex h-7 w-7 items-center justify-center rounded-sm border border-border bg-background text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
            title="Refresh backend status"
            aria-label="Refresh backend status"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", isLoading && "animate-spin")} />
          </button>

          {auth.user && (
            <div className="flex items-center gap-1.5 border-l border-border pl-2">
              <span className="inline-flex items-center gap-1 rounded-sm border border-border bg-background px-2 py-1 font-mono text-[11px] text-foreground">
                {auth.user.role === "administrator" ? (
                  <Shield className="h-3 w-3 text-primary" />
                ) : (
                  <User className="h-3 w-3 text-muted-foreground" />
                )}
                <span className="max-w-[110px] truncate">{auth.user.username}</span>
                <span className="text-[10px] text-muted-foreground uppercase">
                  ({auth.user.role === "administrator" ? "admin" : "assoc"})
                </span>
              </span>
              {!auth.user.is_demo && (
                <button
                  type="button"
                  onClick={() => {
                    setPwStatus(null);
                    setPwModalOpen(true);
                  }}
                  title="Change password"
                  aria-label="Change password"
                  className="inline-flex h-7 w-7 items-center justify-center rounded-sm border border-border bg-background text-muted-foreground hover:bg-muted hover:text-foreground"
                >
                  <KeyRound className="h-3.5 w-3.5" />
                </button>
              )}
              <button
                type="button"
                onClick={() => void auth.signOut()}
                title="Sign out"
                aria-label="Sign out"
                className="inline-flex h-7 items-center gap-1 rounded-sm border border-border bg-background px-2 font-mono text-[11px] text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
              >
                <LogOut className="h-3 w-3" />
                <span className="hidden sm:inline">Sign out</span>
              </button>
            </div>
          )}
        </div>
      </header>

      {pwModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="w-full max-w-md rounded-sm border border-border bg-card p-5 shadow-lg">
            <h2 className="font-serif text-lg font-semibold text-foreground">Change Password</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Minimum 10 characters with at least one letter and one digit. Other active sessions
              will be revoked.
            </p>
            <form onSubmit={(e) => void handlePasswordSubmit(e)} className="mt-4 space-y-3">
              <div>
                <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                  Current Password
                </label>
                <input
                  type="password"
                  required
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                />
              </div>
              <div>
                <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                  New Password
                </label>
                <input
                  type="password"
                  required
                  minLength={10}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                />
              </div>
              {pwStatus && (
                <div
                  className={cn(
                    "rounded-sm border px-3 py-2 text-xs",
                    pwStatus.type === "ok"
                      ? "border-primary/30 bg-accent text-success"
                      : "border-destructive/30 bg-destructive/10 text-destructive",
                  )}
                >
                  {pwStatus.text}
                </div>
              )}
              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setPwModalOpen(false)}
                  className="rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground hover:bg-muted"
                >
                  Close
                </button>
                <button
                  type="submit"
                  disabled={pwBusy}
                  className="rounded-sm bg-primary px-4 py-1.5 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
                >
                  {pwBusy ? "Saving…" : "Update password"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </>
  );
}
