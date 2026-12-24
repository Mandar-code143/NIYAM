import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Lock, Scale, UserCheck } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { ApiClientError, loginDemoReviewer, loginUser } from "@/lib/api";

export const Route = createFileRoute("/login")({
  head: () => ({
    meta: [{ title: "Sign In — NIYAM Statutory Workstation" }],
  }),
  component: LoginPage,
});

function LoginPage() {
  const auth = useAuth();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [demoSubmitting, setDemoSubmitting] = useState(false);

  useEffect(() => {
    if (auth.setupRequired) {
      void navigate({ to: "/setup" });
    } else if (auth.user) {
      void navigate({ to: "/" });
    }
  }, [auth.setupRequired, auth.user, navigate]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg(null);
    setSubmitting(true);
    try {
      const session = await loginUser({ identifier, password });
      auth.applySession(session.user, session.csrf_token);
      void navigate({ to: "/" });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Unable to sign in. Verify the backend is running.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDemoLogin() {
    setErrorMsg(null);
    setDemoSubmitting(true);
    try {
      const session = await loginDemoReviewer();
      auth.applySession(session.user, session.csrf_token);
      void navigate({ to: "/" });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Unable to start reviewer demo session. Verify the backend is running.");
      }
    } finally {
      setDemoSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background px-4 py-12">
      <div className="w-full max-w-md rounded-sm border border-border bg-card p-7 shadow-xs">
        <div className="flex items-center gap-3 border-b border-border pb-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-sm border border-border bg-sidebar text-sidebar-primary">
            <Scale className="h-4 w-4" />
          </div>
          <div>
            <div className="font-serif text-xl font-semibold text-foreground">NIYAM</div>
            <div className="font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
              Cited Statutory Research Workstation
            </div>
          </div>
        </div>

        <div className="mt-5">
          <h1 className="font-serif text-2xl font-semibold text-foreground">Sign in</h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Authenticate with your firm username or email to access private matters, threads, and
            uploads.
          </p>
        </div>

        {auth.sessionExpiredNotice && (
          <div className="mt-4 rounded-sm border border-warning/35 bg-gold-soft px-3 py-2 text-xs text-warning">
            {auth.sessionExpiredNotice}
          </div>
        )}

        {auth.isOffline && (
          <div className="mt-4 rounded-sm border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            Python FastAPI backend is offline. Start uvicorn on port 8000 before signing in.
          </div>
        )}

        {auth.demoMode && (
          <div className="mt-5 rounded-sm border border-primary/35 bg-accent/60 p-4">
            <div className="font-mono text-[10px] font-medium tracking-wider text-primary uppercase">
              Reviewer Demo Access
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              Explore NIYAM with a shared Associate-role reviewer account. No username or password
              required. Administrator controls remain restricted.
            </p>
            <button
              type="button"
              onClick={() => void handleDemoLogin()}
              disabled={demoSubmitting || submitting || auth.isOffline}
              className="mt-3 inline-flex h-10 w-full items-center justify-center gap-2 rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-50"
            >
              <UserCheck className="h-3.5 w-3.5" />
              <span>{demoSubmitting ? "Entering reviewer session…" : "Continue as Reviewer"}</span>
            </button>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-5 space-y-4">
          <div>
            <label
              htmlFor="login-identifier"
              className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
            >
              Username or Email
            </label>
            <input
              id="login-identifier"
              type="text"
              required
              autoComplete="username"
              placeholder="Enter username or email"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              className="mt-1 h-10 w-full rounded-sm border border-border-strong bg-background px-3 text-sm text-foreground focus:border-primary focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
            >
              Password
            </label>
            <input
              id="login-password"
              type="password"
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 h-10 w-full rounded-sm border border-border-strong bg-background px-3 text-sm text-foreground focus:border-primary focus:outline-none"
            />
          </div>

          {errorMsg && (
            <div className="rounded-sm border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive">
              {errorMsg}
            </div>
          )}

          <button
            type="submit"
            disabled={submitting || demoSubmitting || auth.isOffline}
            className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-50"
          >
            <Lock className="h-3.5 w-3.5" />
            <span>{submitting ? "Signing in…" : "Sign in"}</span>
          </button>
        </form>

        {!auth.demoMode && (
          <div className="mt-5 border-t border-border pt-4 text-center text-[11px] text-muted-foreground">
            First-time deployment without an administrator?{" "}
            <Link to="/setup" className="font-mono text-primary hover:underline">
              Check setup status
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
