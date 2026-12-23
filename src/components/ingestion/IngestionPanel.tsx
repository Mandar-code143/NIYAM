import { Loader2, Play, RotateCcw } from "lucide-react";

import type { IngestionStatusResponse } from "@/lib/api";
import { IngestionSteps } from "./IngestionSteps";
import { IngestionWarnings } from "./IngestionWarnings";

interface IngestionPanelProps {
  statusData: IngestionStatusResponse | undefined;
  isLoading: boolean;
  isRunningMutation: boolean;
  isOffline: boolean;
  onRunAll: (force?: boolean) => void;
  onRetryDocument: (documentId: string) => void;
}

export function IngestionPanel({
  statusData,
  isLoading,
  isRunningMutation,
  isOffline,
  onRunAll,
  onRetryDocument,
}: IngestionPanelProps) {
  const busy = Boolean(statusData?.running) || isRunningMutation;

  return (
    <div className="space-y-5">
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-sm border border-border bg-card p-5">
        <div>
          <h2 className="font-serif text-xl font-semibold text-foreground">
            Corpus Ingestion Pipeline
          </h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Source verification, PyMuPDF page extraction, statutory section parsing, chunk
            generation, and SQLite persistence.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={busy || isOffline}
            onClick={() => onRunAll(false)}
            className="inline-flex items-center gap-2 rounded-sm bg-primary px-4 py-2 text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {busy ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5" />
            )}
            <span>{busy ? "Ingestion running…" : "Run ingestion"}</span>
          </button>

          <button
            type="button"
            disabled={busy || isOffline}
            onClick={() => onRunAll(true)}
            className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-2 font-mono text-xs text-foreground transition-colors hover:bg-muted disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reprocess all</span>
          </button>
        </div>
      </section>

      {isOffline ? (
        <div className="rounded-sm border border-destructive/30 bg-card p-5 text-sm text-muted-foreground">
          Backend is offline. Start the Python FastAPI server to inspect live ingestion status or
          execute corpus ingestion.
        </div>
      ) : isLoading ? (
        <div className="rounded-sm border border-border bg-card p-8 text-center text-sm text-muted-foreground">
          Loading ingestion status…
        </div>
      ) : (
        <div className="space-y-4">
          {(statusData?.documents ?? []).map((doc) => (
            <section key={doc.document_id} className="rounded-sm border border-border bg-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-3 pb-3">
                <div>
                  <div className="font-mono text-sm font-semibold text-foreground">
                    {doc.document_id}
                  </div>
                  <div className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                    Pages: {doc.pages_processed ?? "—"} · Provisions: {doc.provisions_parsed ?? "—"}{" "}
                    · Chunks: {doc.chunks_created ?? "—"}
                  </div>
                </div>

                <button
                  type="button"
                  disabled={busy}
                  onClick={() => onRetryDocument(doc.document_id)}
                  className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground transition-colors hover:bg-muted disabled:opacity-50"
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>Re-run document</span>
                </button>
              </div>

              <IngestionSteps doc={doc} />
              <IngestionWarnings warnings={doc.warnings} />
            </section>
          ))}
        </div>
      )}
    </div>
  );
}
