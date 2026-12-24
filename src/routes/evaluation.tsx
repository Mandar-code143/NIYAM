import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { EvaluationCaseInspector } from "@/components/evaluation/EvaluationCaseInspector";
import { EvaluationCaseTable } from "@/components/evaluation/EvaluationCaseTable";
import { EvaluationComparePanel } from "@/components/evaluation/EvaluationComparePanel";
import { EvaluationKpiGrid } from "@/components/evaluation/EvaluationKpiGrid";
import { EvaluationRunControls } from "@/components/evaluation/EvaluationRunControls";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import {
  ApiClientError,
  getEvaluationDataset,
  getEvaluationRun,
  listEvaluationRuns,
  startEvaluationRun,
} from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/evaluation")({
  head: () => ({
    meta: [{ title: "Evaluation — NIYAM Legal Research Workstation" }],
  }),
  component: EvaluationPage,
});

function EvaluationPage() {
  const queryClient = useQueryClient();
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);

  const datasetQuery = useQuery({
    queryKey: ["evaluation-dataset"],
    queryFn: ({ signal }) => getEvaluationDataset(signal),
    retry: false,
  });

  const runsQuery = useQuery({
    queryKey: ["evaluation-runs"],
    queryFn: ({ signal }) => listEvaluationRuns({ limit: 30, offset: 0 }, signal),
    retry: false,
  });

  const runs = runsQuery.data?.runs ?? [];
  const activeRunId = selectedRunId ?? runs[0]?.run_id ?? null;

  const runDetailQuery = useQuery({
    queryKey: ["evaluation-run-detail", activeRunId],
    queryFn: ({ signal }) => getEvaluationRun(activeRunId!, signal),
    enabled: Boolean(activeRunId),
    retry: false,
  });

  const runMutation = useMutation({
    mutationFn: (payload: {
      mode: "retrieval_only" | "full_answer" | "selected_cases";
      caseIds?: string[];
      includeLlm?: boolean;
    }) => startEvaluationRun(payload),
    onSuccess: async (createdRun) => {
      setSelectedRunId(createdRun.run_id);
      setSelectedCaseId(createdRun.cases[0]?.case_id ?? null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["evaluation-runs"] }),
        queryClient.invalidateQueries({ queryKey: ["evaluation-run-detail", createdRun.run_id] }),
      ]);
    },
  });

  const isOffline =
    runsQuery.isError &&
    (!(runsQuery.error instanceof ApiClientError) || runsQuery.error.isOffline);

  const activeRun = runDetailQuery.data;
  const inspectedCase =
    activeRun?.cases.find((c) => c.case_id === selectedCaseId) ?? activeRun?.cases[0] ?? null;

  return (
    <AppShell title="Evaluation" breadcrumb="Quality & Benchmarks">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Reproducible Legal Retrieval &amp; Citation Metrics
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Day 4 Evaluation Dashboard
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Execute the validated 40-question evaluation fixture, inspect per-case retrieval and
            verified citation outcomes, compare historical runs, and export JSON/CSV reports.
          </p>
        </div>

        <EvaluationRunControls
          dataset={datasetQuery.data}
          datasetError={
            datasetQuery.isError && datasetQuery.error instanceof Error
              ? datasetQuery.error.message
              : null
          }
          isRunning={runMutation.isPending}
          isOffline={isOffline}
          onStartRun={(payload) => runMutation.mutate(payload)}
          onRefreshRuns={() => {
            void datasetQuery.refetch();
            void runsQuery.refetch();
          }}
        />

        {runMutation.isError && (
          <ResearchError
            isOffline={runMutation.error instanceof ApiClientError && runMutation.error.isOffline}
            message={
              runMutation.error instanceof Error
                ? runMutation.error.message
                : "Evaluation execution failed."
            }
          />
        )}

        {isOffline ? (
          <ResearchError
            isOffline={true}
            message="Connect the Python FastAPI backend to load saved evaluation runs or execute the 40-question suite."
          />
        ) : runsQuery.isPending ? (
          <div className="rounded-sm border border-border bg-card p-8 text-center font-mono text-xs text-muted-foreground">
            Loading persisted evaluation history…
          </div>
        ) : runs.length === 0 ? (
          <section className="rounded-sm border border-border bg-card p-8 text-center">
            <h2 className="font-serif text-xl font-medium text-foreground">
              No evaluation run yet
            </h2>
            <p className="mx-auto mt-2 max-w-md text-xs leading-relaxed text-muted-foreground">
              Click &ldquo;Start evaluation run&rdquo; above (Retrieval-only mode runs locally with
              zero Gemini quota) to generate and store your first reproducible report.
            </p>
          </section>
        ) : (
          <div className="space-y-6">
            <section className="rounded-sm border border-border bg-card p-4">
              <div className="mb-2 font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
                Persisted Runs ({runs.length})
              </div>
              <div className="flex flex-wrap gap-2">
                {runs.map((r) => (
                  <button
                    key={r.run_id}
                    type="button"
                    onClick={() => {
                      setSelectedRunId(r.run_id);
                      setSelectedCaseId(null);
                    }}
                    className={cn(
                      "rounded-sm border px-3 py-1.5 text-left font-mono text-xs transition-colors",
                      r.run_id === activeRunId
                        ? "border-primary/60 bg-accent text-foreground"
                        : "border-border bg-background text-muted-foreground hover:text-foreground",
                    )}
                  >
                    {r.run_id} · {r.mode} · {r.passed_cases}/{r.total_cases}
                  </button>
                ))}
              </div>
            </section>

            {runDetailQuery.isPending ? (
              <div className="rounded-sm border border-border bg-card p-8 text-center font-mono text-xs text-muted-foreground">
                Loading evaluation run details…
              </div>
            ) : runDetailQuery.isError ? (
              <ResearchError
                isOffline={false}
                message={
                  runDetailQuery.error instanceof Error
                    ? runDetailQuery.error.message
                    : "Could not load evaluation run report."
                }
              />
            ) : activeRun ? (
              <>
                <EvaluationKpiGrid run={activeRun} />
                <EvaluationCaseTable
                  cases={activeRun.cases}
                  selectedCaseId={inspectedCase?.case_id ?? null}
                  onSelectCase={setSelectedCaseId}
                />
                <EvaluationCaseInspector caseItem={inspectedCase} />
                <EvaluationComparePanel runs={runs} />
              </>
            ) : null}
          </div>
        )}
      </div>
    </AppShell>
  );
}
