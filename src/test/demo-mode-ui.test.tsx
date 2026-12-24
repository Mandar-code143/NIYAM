import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";

const mockNavigate = vi.fn();

vi.mock("@tanstack/react-router", async () => {
  const actual =
    await vi.importActual<typeof import("@tanstack/react-router")>("@tanstack/react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
    useRouterState: ({ select }: { select: (s: { location: { pathname: string } }) => unknown }) =>
      select({ location: { pathname: "/" } }),
    Link: ({
      children,
      to,
      className,
    }: {
      children: React.ReactNode;
      to: string;
      className?: string;
    }) => (
      <a href={to} className={className}>
        {children}
      </a>
    ),
  };
});

const mockUseAuth = vi.fn();
vi.mock("@/components/auth/AuthContext", () => ({
  useAuth: () => mockUseAuth(),
}));

const mockLoginDemoReviewer = vi.fn();
vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    loginDemoReviewer: () => mockLoginDemoReviewer(),
    getHealth: vi.fn().mockResolvedValue({
      status: "ok",
      database_connected: true,
      document_count: 4,
      section_count: 209,
      chunk_count: 237,
      gemini_configured: true,
      llm_configured: true,
      llm_provider: "gemini",
      auth_initialized: false,
      app_version: "1.0.0",
    }),
  };
});

import { AppShell } from "@/components/layout/AppShell";
import { Route as LoginRoute } from "@/routes/login";
import { Route as SetupRoute } from "@/routes/setup";

describe("Reviewer Demo Access UI", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("hides the Reviewer Demo Access panel when demo mode is disabled", () => {
    mockUseAuth.mockReturnValue({
      hasAuthProvider: true,
      user: null,
      setupRequired: false,
      demoMode: false,
      isLoading: false,
      isOffline: false,
      sessionExpiredNotice: null,
      applySession: vi.fn(),
      signOut: vi.fn(),
      refreshSession: vi.fn(),
    });

    const LoginComp = LoginRoute.options.component!;
    render(<LoginComp />);
    expect(screen.queryByText(/Reviewer Demo Access/i)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Continue as Reviewer/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Check setup status/i)).toBeInTheDocument();
  });

  it("shows Reviewer Demo Access when enabled and completes demo sign-in", async () => {
    const applySession = vi.fn();
    mockLoginDemoReviewer.mockResolvedValue({
      user: {
        id: "demo-1",
        username: "reviewer_demo",
        email: "reviewer.demo@local.invalid",
        full_name: "CEHPOINT Reviewer (Demo)",
        role: "associate",
        is_active: true,
        is_demo: true,
        created_at: "2026-12-24T00:00:00Z",
      },
      csrf_token: "csrf-demo-token",
      expires_at: "2026-12-25T00:00:00Z",
    });

    mockUseAuth.mockReturnValue({
      hasAuthProvider: true,
      user: null,
      setupRequired: false,
      demoMode: true,
      isLoading: false,
      isOffline: false,
      sessionExpiredNotice: null,
      applySession,
      signOut: vi.fn(),
      refreshSession: vi.fn(),
    });

    const LoginComp = LoginRoute.options.component!;
    render(<LoginComp />);
    expect(screen.getByText(/Reviewer Demo Access/i)).toBeInTheDocument();
    expect(screen.queryByText(/Check setup status/i)).not.toBeInTheDocument();

    const btn = screen.getByRole("button", { name: /Continue as Reviewer/i });
    fireEvent.click(btn);

    await waitFor(() => {
      expect(mockLoginDemoReviewer).toHaveBeenCalledTimes(1);
      expect(applySession).toHaveBeenCalledWith(
        expect.objectContaining({ username: "reviewer_demo", role: "associate", is_demo: true }),
        "csrf-demo-token",
      );
      expect(mockNavigate).toHaveBeenCalledWith({ to: "/" });
    });
  });

  it("disables Administrator setup form on /setup when demo mode is enabled", () => {
    mockUseAuth.mockReturnValue({
      hasAuthProvider: true,
      user: null,
      setupRequired: false,
      demoMode: true,
      isLoading: false,
      isOffline: false,
      sessionExpiredNotice: null,
      applySession: vi.fn(),
      signOut: vi.fn(),
      refreshSession: vi.fn(),
    });

    const SetupComp = SetupRoute.options.component!;
    render(<SetupComp />);
    expect(
      screen.getByText(/Administrator initialization is disabled in Reviewer Demo Mode/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /Initialize Administrator Account/i }),
    ).not.toBeInTheDocument();
  });

  it("displays the shared Reviewer Demo warning banner after login", () => {
    mockUseAuth.mockReturnValue({
      hasAuthProvider: true,
      user: {
        id: "demo-1",
        username: "reviewer_demo",
        email: "reviewer.demo@local.invalid",
        full_name: "CEHPOINT Reviewer (Demo)",
        role: "associate",
        is_active: true,
        is_demo: true,
        created_at: "2026-12-24T00:00:00Z",
      },
      setupRequired: false,
      demoMode: true,
      isLoading: false,
      isOffline: false,
      sessionExpiredNotice: null,
      applySession: vi.fn(),
      signOut: vi.fn(),
      refreshSession: vi.fn(),
    });

    const qc = new QueryClient();
    render(
      <QueryClientProvider client={qc}>
        <AppShell title="Research" breadcrumb="Workspace">
          <div>Workspace Body</div>
        </AppShell>
      </QueryClientProvider>,
    );

    expect(
      screen.getByText(
        "Reviewer Demo Account — Shared assessment environment. Please do not upload confidential documents.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Change password/i })).not.toBeInTheDocument();
  });
});
