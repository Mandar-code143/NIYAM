import { Link, useRouterState } from "@tanstack/react-router";
import {
  BarChart3,
  BookOpen,
  Briefcase,
  Database,
  MessageSquare,
  Scale,
  Search,
  Settings,
  ShieldCheck,
  X,
} from "lucide-react";

import { useAuth } from "@/components/auth/AuthContext";
import { cn } from "@/lib/utils";

interface SidebarProps {
  openMobile: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS = [
  {
    to: "/" as const,
    label: "Research",
    description: "Cited statutory queries",
    icon: Search,
    adminOnly: false,
  },
  {
    to: "/matters" as const,
    label: "Matters",
    description: "Client & case workspaces",
    icon: Briefcase,
    adminOnly: false,
  },
  {
    to: "/threads" as const,
    label: "Threads",
    description: "Saved sessions & pins",
    icon: MessageSquare,
    adminOnly: false,
  },
  {
    to: "/sources" as const,
    label: "Statutory Library",
    description: "Acts, rules & uploads",
    icon: BookOpen,
    adminOnly: false,
  },
  {
    to: "/evaluation" as const,
    label: "Evaluation",
    description: "40-case benchmark & metrics",
    icon: BarChart3,
    adminOnly: false,
  },
  {
    to: "/ingestion" as const,
    label: "Ingestion & Upload",
    description: "Corpus, PDF & HTML import",
    icon: Database,
    adminOnly: false,
  },
  {
    to: "/settings" as const,
    label: "Settings & Usage",
    description: "LLM provider & latency logs",
    icon: Settings,
    adminOnly: false,
  },
  {
    to: "/admin/users" as const,
    label: "Users (Admin)",
    description: "Associate accounts & roles",
    icon: ShieldCheck,
    adminOnly: true,
  },
];

export function Sidebar({ openMobile, onCloseMobile }: SidebarProps) {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const auth = useAuth();
  const visibleItems = NAV_ITEMS.filter(
    (item) => !item.adminOnly || !auth.hasAuthProvider || auth.user?.role === "administrator",
  );

  return (
    <>
      {openMobile && (
        <div
          className="fixed inset-0 z-40 bg-black/40 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex w-64 shrink-0 flex-col border-r border-sidebar-border bg-sidebar text-sidebar-foreground transition-transform duration-150 lg:static lg:translate-x-0",
          openMobile ? "translate-x-0" : "-translate-x-full",
        )}
        aria-label="Primary navigation"
      >
        <div className="flex items-center justify-between border-b border-sidebar-border px-5 py-5">
          <Link to="/" onClick={onCloseMobile} className="group flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-sm border border-sidebar-border bg-sidebar-accent text-sidebar-primary">
              <Scale className="h-4 w-4" strokeWidth={1.75} />
            </div>
            <div>
              <div className="font-serif text-lg font-semibold tracking-wide text-sidebar-foreground">
                NIYAM
              </div>
              <div className="font-mono text-[10px] tracking-[0.14em] text-sidebar-foreground/60 uppercase">
                Statutory Workstation
              </div>
            </div>
          </Link>
          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-sm p-1 text-sidebar-foreground/70 hover:bg-sidebar-accent hover:text-sidebar-foreground lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
          <div className="px-2 pb-2 font-mono text-[10px] tracking-[0.16em] text-sidebar-foreground/50 uppercase">
            Workspace
          </div>
          {visibleItems.map((item) => {
            const active = item.to === "/" ? pathname === "/" : pathname.startsWith(item.to);
            const Icon = item.icon;
            return (
              <Link
                key={item.to}
                to={item.to}
                onClick={onCloseMobile}
                className={cn(
                  "flex items-start gap-3 rounded-sm px-3 py-2 text-sm transition-colors",
                  active
                    ? "bg-sidebar-accent text-sidebar-accent-foreground"
                    : "text-sidebar-foreground/75 hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
                )}
              >
                <Icon
                  className={cn(
                    "mt-0.5 h-4 w-4 shrink-0",
                    active ? "text-sidebar-primary" : "text-sidebar-foreground/60",
                  )}
                  strokeWidth={1.75}
                />
                <div className="min-w-0">
                  <div className="font-medium leading-tight">{item.label}</div>
                  <div className="mt-0.5 text-xs text-sidebar-foreground/55">
                    {item.description}
                  </div>
                </div>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-sidebar-border px-5 py-4">
          <div className="font-mono text-[10px] tracking-[0.14em] text-sidebar-foreground/55 uppercase">
            Jurisdiction Scope
          </div>
          <p className="mt-1.5 text-xs leading-relaxed text-sidebar-foreground/70">
            Indian IT Act 2000, IT SPDI Rules 2011, DPDP Act 2023, DPDP Rules 2025 &amp; custom
            uploads.
          </p>
          <p className="mt-2 font-mono text-[11px] text-sidebar-foreground/50">
            v1.0.0 · Statutory Reference Only
          </p>
        </div>
      </aside>
    </>
  );
}
