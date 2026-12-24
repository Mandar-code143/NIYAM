import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Scale, ShieldCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { ApiClientError, setupAdministrator } from "@/lib/api";

export const Route = createFileRoute("/setup")({
  head: () => ({
    meta: [{ title: "First-Run Setup — NIYAM Statutory Workstation" }],
  }),
  component: SetupPage,
});

function SetupPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState("admin");
  const [email, setEmail] = useState("admin@firm.in");
  const [fullName, setFullName] = useState("Mandar Deshmukh");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (auth.user) {
      void navigate({ to: "/" });
    }
  }, [auth.user, navigate]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    if (password !== confirmPassword) {
      setErrorMsg("Passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      const session = await setupAdministrator({
        username,
        email,
        full_name: fullName,
        password,
      });
      auth.applySession(session.user, session.csrf_token);
      void navigate({ to: "/" });
    } catch (err) {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Administrator setup failed.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <div className="w-full max-w-lg rounded-sm border border-border bg-card p-7 shadow-xs">
        <div className="flex items-center gap-3 border-b border-border pb-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-sm border border-border bg-sidebar text-sidebar-primary">
            <Scale className="h-4 w-4" />
          </div>
          <div>
            <div className="font-serif text-xl font-semibold text-foreground">
              NIYAM Initial Setup
            </div>
            <div className="font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
              First-Run Administrator Account
            </div>
          </div>
        </div>

        {auth.isOffline ? (
          <div className="mt-5 rounded-sm border border-destructive/35 bg-destructive/10 p-4 text-xs text-destructive">
            Backend service is offline. Start FastAPI on port 8000 to initialize NIYAM.
          </div>
        ) : auth.demoMode ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-sm border border-warning/35 bg-gold-soft p-4 text-sm text-foreground">
              Administrator initialization is disabled in Reviewer Demo Mode. Use Reviewer Demo
              Access on the Sign In page to explore NIYAM with Associate permissions.
            </div>
            <Link
              to="/login"
              className="inline-flex h-10 w-full items-center justify-center rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90"
            >
              Go to Sign In
            </Link>
          </div>
        ) : !auth.isLoading && !auth.setupRequired ? (
          <div className="mt-6 space-y-4">
            <div className="rounded-sm border border-border bg-background p-4 text-sm text-foreground">
              Administrator setup is already complete. Public self-registration is disabled.
            </div>
            <Link
              to="/login"
              className="inline-flex h-10 w-full items-center justify-center rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90"
            >
              Proceed to Sign In
            </Link>
          </div>
        ) : (
          <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-3.5">
            <p className="text-xs text-muted-foreground">
              Create the workstation administrator account. Pre-existing local threads (if upgrading
              from Day 1–4) are safely assigned to this first administrator.
            </p>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                  Username
                </label>
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                />
              </div>
              <div>
                <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                  Email
                </label>
                <input
                  type="email"
                  required
                  placeholder="admin@firm.in"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                />
              </div>
            </div>

            <div>
              <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                Full Name
              </label>
              <input
                type="text"
                required
                placeholder="Managing Partner / Lead Counsel"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
              />
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                  Password (10+ chars, letters &amp; digits)
                </label>
                <input
                  type="password"
                  required
                  minLength={10}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                />
              </div>
              <div>
                <label className="block font-mono text-[10px] text-muted-foreground uppercase">
                  Confirm Password
                </label>
                <input
                  type="password"
                  required
                  minLength={10}
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                />
              </div>
            </div>

            {errorMsg && (
              <div className="rounded-sm border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive">
                {errorMsg}
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            >
              <ShieldCheck className="h-4 w-4" />
              <span>
                {submitting ? "Creating Administrator…" : "Initialize Administrator Account"}
              </span>
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
