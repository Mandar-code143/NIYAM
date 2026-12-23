import { AlertTriangle, CheckCircle2, Clock, XCircle } from "lucide-react";

import { cn } from "@/lib/utils";

interface SourceStatusProps {
  status: string;
  labelPrefix?: string;
}

export function SourceStatus({ status, labelPrefix }: SourceStatusProps) {
  const normalized = status.toLowerCase();

  let tone = "border-border bg-muted text-muted-foreground";
  let Icon = Clock;

  if (normalized === "completed" || normalized === "valid_pdf" || normalized === "parsed") {
    tone = "border-primary/25 bg-accent text-success";
    Icon = CheckCircle2;
  } else if (normalized === "needs_review") {
    tone = "border-warning/35 bg-gold-soft text-warning";
    Icon = AlertTriangle;
  } else if (
    normalized === "failed" ||
    normalized === "missing_source" ||
    normalized === "missing" ||
    normalized === "invalid_pdf"
  ) {
    tone = "border-destructive/30 bg-destructive/10 text-destructive";
    Icon = XCircle;
  }

  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 font-mono text-[11px]",
        tone,
      )}
    >
      <Icon className="h-3 w-3 shrink-0" />
      <span>{labelPrefix ? `${labelPrefix}: ${status}` : status}</span>
    </span>
  );
}
