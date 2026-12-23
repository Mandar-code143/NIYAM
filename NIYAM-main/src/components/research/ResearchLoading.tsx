import { Loader2 } from "lucide-react";

export function ResearchLoading() {
  return (
    <div className="rounded-sm border border-border bg-card p-6">
      <div className="flex items-center gap-3 text-sm font-medium text-foreground">
        <Loader2 className="h-4 w-4 animate-spin text-primary" />
        <span>Retrieving statutory provisions and verifying citations…</span>
      </div>
      <div className="mt-4 space-y-2.5">
        <div className="h-3.5 w-3/4 rounded-sm bg-muted" />
        <div className="h-3.5 w-full rounded-sm bg-muted" />
        <div className="h-3.5 w-5/6 rounded-sm bg-muted" />
      </div>
    </div>
  );
}
