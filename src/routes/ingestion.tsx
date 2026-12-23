import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { CheckCircle2, Database, Loader2, RefreshCw } from "lucide-react";

import { CustomDocumentImportPanel } from "@/components/ingestion/CustomDocumentImportPanel";
import { IngestionPanel } from "@/components/ingestion/IngestionPanel";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import {
  ApiClientError,
  getIngestionStatus,
  getRetrievalStatus,
  runIngestion,
  triggerReindex,
} from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/ingestion")({
  head: () => ({
    meta: [{ title: "Ingestion Status — NIYAM Legal Research Workstation" }],
  }),
  component: IngestionPage,
});

function IngestionPage() {
  const queryClient = useQueryClient();

  const statusQuery = useQuery({
    queryKey: ["ingestion-status"],
    queryFn: ({ signal }) => getIngestionStatus(signal),
    retry: false,
    refetchInterval: (query) => (query.state.data?.running ? 2_000 : false),
  });

  const retrievalStatusQuery = useQuery({
    queryKey: ["retrieval-status"],
    queryFn: ({ signal }) => getRetrievalStatus(signal),
    retry: false,
  });

  const runMutation = useMutation({
    mutationFn: (opts: { documentIds?: string[]; force?: boolean }) => runIngestion(opts),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ingestion-status"] });
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
      void queryClient.invalidateQueries({ queryKey: ["backend-health"] });
      void queryClient.invalidateQueries({ queryKey: ["retrieval-status"] });
    },
  });

  const reindexMutation = useMutation({
    mutationFn: (forceRebuild: boolean) => triggerReindex({ forceRebuild }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["retrieval-status"] });
    },
  });

  const isOffline =
    statusQuery.isError &&
    (!(statusQuery.error instanceof ApiClientError) || statusQuery.error.isOffline);

  const rStatus = retrievalStatusQuery.data;

  return (
    <AppShell title="Ingestion status" breadcrumb="Pipeline">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Deterministic Corpus &amp; Vector Pipeline
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Ingestion &amp; Index Status
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Track page-by-page extraction, statutory section parsing, chunk generation, SQLite FTS5
            sync, and ChromaDB vector indexing.
          </p>
        </div>

        {!isOffline && rStatus && (
          <section className="rounded-sm border border-border bg-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <Database className="h-4 w-4 text-primary" />
                  <h2 className="font-serif text-lg font-semibold text-foreground">
                    Hybrid Retrieval &amp; Vector Index
                  </h2>
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 rounded-sm border px-2 py-0.5 font-mono text-[11px]",
                      rStatus.index_in_sync && rStatus.fts5_in_sync
                        ? "border-primary/25 bg-accent text-success"
                        : "border-warning/35 bg-gold-soft text-warning",
                    )}
                  >
                    {rStatus.index_in_sync && rStatus.fts5_in_sync && (
                      <CheckCircle2 className="h-3 w-3" />
                    )}
                    {rStatus.index_in_sync && rStatus.fts5_in_sync
                      ? "Indexes synchronized"
                      : "Sync recommended"}
                  </span>
                </div>
                <p className="mt-1 font-mono text-xs text-muted-foreground">
                  Chroma: {rStatus.collection_name} ({rStatus.indexed_chunk_count}/
                  {rStatus.expected_chunk_count} chunks) · Model: {rStatus.embedding_model}
                  {rStatus.embedding_dimension ? ` (${rStatus.embedding_dimension}d)` : ""} · FTS5:{" "}
                  {rStatus.fts5_available
                    ? rStatus.fts5_in_sync
                      ? "in sync"
                      : "out of sync"
                    : "fallback"}
                </p>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={reindexMutation.isPending}
                  onClick={() => reindexMutation.mutate(false)}
                  className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground transition-colors hover:bg-muted disabled:opacity-50"
                >
                  {reindexMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="h-3.5 w-3.5" />
                  )}
                  <span>Sync indexes</span>
                </button>
                <button
                  type="button"
                  disabled={reindexMutation.isPending}
                  onClick={() => reindexMutation.mutate(true)}
                  className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground transition-colors hover:bg-muted disabled:opacity-50"
                >
                  <span>Rebuild Chroma</span>
                </button>
              </div>
            </div>

            {rStatus.degraded_reasons.length > 0 && (
              <div className="mt-3 rounded-sm border border-warning/30 bg-gold-soft p-2.5 text-xs text-warning">
                {rStatus.degraded_reasons.join(" · ")}
              </div>
            )}
          </section>
        )}

        {runMutation.isError && (
          <ResearchError
            isOffline={runMutation.error instanceof ApiClientError && runMutation.error.isOffline}
            message={
              runMutation.error instanceof Error
                ? runMutation.error.message
                : "Ingestion run failed."
            }
          />
        )}

        <CustomDocumentImportPanel isOffline={isOffline} />

        <IngestionPanel
          statusData={statusQuery.data}
          isLoading={statusQuery.isPending}
          isRunningMutation={runMutation.isPending}
          isOffline={isOffline}
          onRunAll={(force = false) => runMutation.mutate({ force })}
          onRetryDocument={(docId) => runMutation.mutate({ documentIds: [docId], force: true })}
        />
      </div>
    </AppShell>
  );
}
