import { ChevronRight, Menu, RefreshCw } from "lucide-react";

import type { HealthResponse } from "@/lib/api";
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
  const connected = Boolean(health?.database_connected) && !isOffline;

  return (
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
          <ChevronRight className="h-3.5 w-3.5 text-muted-foreground/70 hidden sm:inline" />
          <span className="font-medium text-foreground hidden sm:inline">{title}</span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2.5 text-xs">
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
                health.gemini_configured
                  ? "border-primary/25 bg-accent text-accent-foreground"
                  : "border-warning/30 bg-gold-soft text-warning",
              )}
            >
              <span
                className={cn(
                  "h-1.5 w-1.5 rounded-full",
                  health.gemini_configured ? "bg-success" : "bg-warning",
                )}
              />
              {health.gemini_configured ? "Gemini ready" : "Gemini key unset"}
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
      </div>
    </header>
  );
}
