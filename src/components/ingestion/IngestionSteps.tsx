import { AlertTriangle, CheckCircle2, Clock, Loader2, XCircle } from "lucide-react";

import type { IngestionDocumentStatus } from "@/lib/api";
import { cn } from "@/lib/utils";

interface IngestionStepsProps {
  doc: IngestionDocumentStatus;
}

function StepIcon({ status }: { status: string }) {
  const s = status.toLowerCase();
  if (s === "completed" || s === "valid_pdf") {
    return <CheckCircle2 className="h-3.5 w-3.5 text-success" />;
  }
  if (s === "needs_review") {
    return <AlertTriangle className="h-3.5 w-3.5 text-warning" />;
  }
  if (s === "failed" || s === "missing" || s === "invalid_pdf") {
    return <XCircle className="h-3.5 w-3.5 text-destructive" />;
  }
  if (
    s === "validating" ||
    s === "extracting" ||
    s === "parsing" ||
    s === "chunking" ||
    s === "persisting" ||
    s === "running"
  ) {
    return <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />;
  }
  return <Clock className="h-3.5 w-3.5 text-muted-foreground" />;
}

export function IngestionSteps({ doc }: IngestionStepsProps) {
  const stages = [
    { label: "1. Source verification", status: doc.source_status },
    { label: "2. PDF extraction", status: doc.extraction_status },
    { label: "3. Legal parsing", status: doc.parsing_status },
    { label: "4. Chunk generation", status: doc.chunking_status },
    { label: "5. DB persistence", status: doc.persistence_status },
  ];

  return (
    <div className="grid gap-2 sm:grid-cols-5">
      {stages.map((stage) => {
        const s = stage.status.toLowerCase();
        return (
          <div
            key={stage.label}
            className={cn(
              "rounded-sm border p-2.5 text-xs",
              s === "completed" || s === "valid_pdf"
                ? "border-primary/25 bg-accent/50"
                : s === "failed" || s === "missing" || s === "invalid_pdf"
                  ? "border-destructive/30 bg-destructive/10"
                  : s === "needs_review"
                    ? "border-warning/35 bg-gold-soft"
                    : "border-border bg-background",
            )}
          >
            <div className="flex items-center justify-between gap-1.5">
              <span className="truncate font-medium text-foreground">{stage.label}</span>
              <StepIcon status={stage.status} />
            </div>
            <div className="mt-1 font-mono text-[11px] text-muted-foreground">{stage.status}</div>
          </div>
        );
      })}
    </div>
  );
}
