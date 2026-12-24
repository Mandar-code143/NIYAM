import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { Loader2, Lock } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { ApiClientError, getHealth } from "@/lib/api";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

interface AppShellProps {
  title: string;
  breadcrumb: string;
  requireAdmin?: boolean;
  children: ReactNode;
}

export function AppShell({ title, breadcrumb, requireAdmin = false, children }: AppShellProps) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const navigate = useNavigate();
  const auth = useAuth();

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: ({ signal }) => getHealth(signal),
    retry: false,
    refetchInterval: 30_000,
  });

  const isOffline =
    auth.isOffline ||
    (healthQuery.isError &&
      (!(healthQuery.error instanceof ApiClientError) || healthQuery.error.isOffline));

  useEffect(() => {
    if (!auth.hasAuthProvider || auth.isLoading || isOffline) return;
    if (auth.setupRequired) {
      void navigate({ to: "/setup" });
    } else if (!auth.user) {
      void navigate({ to: "/login" });
    }
  }, [auth.hasAuthProvider, auth.isLoading, auth.setupRequired, auth.user, isOffline, navigate]);

  const gateActive =
    auth.hasAuthProvider && !isOffline && (auth.isLoading || auth.setupRequired || !auth.user);

  const deniedAdmin =
    auth.hasAuthProvider &&
    requireAdmin &&
    auth.user !== null &&
    auth.user.role !== "administrator";

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      <Sidebar openMobile={mobileOpen} onCloseMobile={() => setMobileOpen(false)} />

      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          title={title}
          breadcrumb={breadcrumb}
          health={healthQuery.data}
          isOffline={isOffline}
          isLoading={healthQuery.isPending}
          onRefreshHealth={() => void healthQuery.refetch()}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />

        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-8">
          <div className="mx-auto w-full max-w-[1320px]">
            {gateActive ? (
              <div className="mx-auto mt-12 max-w-md rounded-sm border border-border bg-card p-6 text-center">
                {auth.isLoading ? (
                  <div className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
                    <Loader2 className="h-4 w-4 animate-spin text-primary" />
                    <span>Verifying workstation session…</span>
                  </div>
                ) : auth.setupRequired ? (
                  <div className="space-y-3">
                    <div className="font-mono text-xs text-primary uppercase">
                      First-Run Setup Required
                    </div>
                    <p className="text-sm text-muted-foreground">
                      Create the initial administrator account before accessing NIYAM.
                    </p>
                    <Link
                      to="/setup"
                      className="inline-flex rounded-sm bg-primary px-4 py-2 text-xs font-medium text-primary-foreground hover:bg-primary/90"
                    >
                      Open Administrator Setup
                    </Link>
                  </div>
                ) : (
                  <div className="space-y-3">
                    <Lock className="mx-auto h-6 w-6 text-primary" />
                    <div className="font-serif text-lg font-semibold text-foreground">
                      Authentication Required
                    </div>
                    <p className="text-xs text-muted-foreground">
                      {auth.sessionExpiredNotice ||
                        "Please sign in to access private legal research."}
                    </p>
                    <Link
                      to="/login"
                      className="inline-flex rounded-sm bg-primary px-4 py-2 text-xs font-medium text-primary-foreground hover:bg-primary/90"
                    >
                      Go to Sign In
                    </Link>
                  </div>
                )}
              </div>
            ) : deniedAdmin ? (
              <div className="mx-auto mt-12 max-w-md rounded-sm border border-destructive/30 bg-card p-6 text-center">
                <Lock className="mx-auto h-6 w-6 text-destructive" />
                <h2 className="mt-3 font-serif text-xl font-semibold text-foreground">
                  Administrator Access Required
                </h2>
                <p className="mt-2 text-xs text-muted-foreground">
                  Your account role ({auth.user?.role}) cannot access user management controls.
                </p>
                <Link
                  to="/"
                  className="mt-4 inline-flex rounded-sm border border-border bg-background px-4 py-2 font-mono text-xs text-foreground hover:bg-muted"
                >
                  Return to Research
                </Link>
              </div>
            ) : (
              <>
                {auth.user?.is_demo && (
                  <div
                    role="alert"
                    className="mb-5 rounded-sm border border-warning/40 bg-gold-soft px-4 py-2.5 text-xs font-medium text-warning"
                  >
                    Reviewer Demo Account — Shared assessment environment. Please do not upload
                    confidential documents.
                  </div>
                )}
                {children}
              </>
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
