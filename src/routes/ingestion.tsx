import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";

import { IngestionPanel } from "@/components/ingestion/IngestionPanel";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import { ApiClientError, getIngestionStatus, runIngestion } from "@/lib/api";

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

  const runMutation = useMutation({
    mutationFn: (opts: { documentIds?: string[]; force?: boolean }) => runIngestion(opts),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["ingestion-status"] });
      void queryClient.invalidateQueries({ queryKey: ["documents"] });
      void queryClient.invalidateQueries({ queryKey: ["backend-health"] });
    },
  });

  const isOffline =
    statusQuery.isError &&
    (!(statusQuery.error instanceof ApiClientError) || statusQuery.error.isOffline);

  return (
    <AppShell title="Ingestion status" breadcrumb="Pipeline">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Deterministic Corpus Pipeline
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Ingestion &amp; Parsing Status
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Track page-by-page extraction, statutory section parsing, chunk generation, and database
            persistence for each primary PDF.
          </p>
        </div>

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
