import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CheckCircle2 } from "lucide-react";
import { useState } from "react";

import { compareEvaluationRuns, type EvaluationRunSummary } from "@/lib/api";

interface EvaluationComparePanelProps {
  runs: EvaluationRunSummary[];
}

export function EvaluationComparePanel({ runs }: EvaluationComparePanelProps) {
  const [baselineId, setBaselineId] = useState(runs[1]?.run_id ?? "");
  const [candidateId, setCandidateId] = useState(runs[0]?.run_id ?? "");

  const effectiveBaseline = baselineId || runs[1]?.run_id || "";
  const effectiveCandidate = candidateId || runs[0]?.run_id || "";

  const compareQuery = useQuery({
    queryKey: ["evaluation-compare", effectiveBaseline, effectiveCandidate],
    queryFn: ({ signal }) => compareEvaluationRuns(effectiveBaseline, effectiveCandidate, signal),
    enabled:
      Boolean(effectiveBaseline) &&
      Boolean(effectiveCandidate) &&
      effectiveBaseline !== effectiveCandidate,
    retry: false,
  });

  if (runs.length < 2) {
    return (
      <section className="rounded-sm border border-border bg-card p-5 text-xs text-muted-foreground">
        At least two saved evaluation runs are required to compare metrics across runs.
      </section>
    );
  }

  return (
    <section className="rounded-sm border border-border bg-card p-5 space-y-4">
      <div className="border-b border-border pb-3">
        <h2 className="font-serif text-lg font-medium text-foreground">Compare Saved Runs</h2>
        <p className="text-xs text-muted-foreground">
          Compatibility checks verify dataset version, corpus hash, mode, and metric schema before
          comparing deltas.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label
            htmlFor="eval-baseline-run"
            className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
          >
            Baseline Run
          </label>
          <select
            id="eval-baseline-run"
            value={effectiveBaseline}
            onChange={(e) => setBaselineId(e.target.value)}
            className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-2.5 font-mono text-xs text-foreground"
          >
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id} ({r.mode} · {r.passed_cases}/{r.total_cases})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label
            htmlFor="eval-candidate-run"
            className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
          >
            Candidate Run
          </label>
          <select
            id="eval-candidate-run"
            value={effectiveCandidate}
            onChange={(e) => setCandidateId(e.target.value)}
            className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-2.5 font-mono text-xs text-foreground"
          >
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id} ({r.mode} · {r.passed_cases}/{r.total_cases})
              </option>
            ))}
          </select>
        </div>
      </div>

      {effectiveBaseline === effectiveCandidate ? (
        <p className="text-xs text-muted-foreground">Select two distinct runs to compare deltas.</p>
      ) : compareQuery.isPending ? (
        <p className="font-mono text-xs text-muted-foreground">Comparing evaluation runs…</p>
      ) : compareQuery.data ? (
        <div className="space-y-3">
          {compareQuery.data.comparable ? (
            <div className="flex items-center gap-2 rounded-sm border border-primary/30 bg-accent px-3 py-2 text-xs text-success">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              <span>Runs share identical dataset, corpus hash, mode, and metric schema.</span>
            </div>
          ) : (
            <div className="rounded-sm border border-warning/35 bg-gold-soft p-3 text-xs text-warning">
              <div className="flex items-center gap-1.5 font-medium">
                <AlertTriangle className="h-3.5 w-3.5" />
                Comparison Compatibility Warnings
              </div>
              <ul className="mt-1 list-disc pl-4">
                {compareQuery.data.warnings.map((w, idx) => (
                  <li key={idx}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
            {Object.entries(compareQuery.data.deltas).map(([k, delta]) => (
              <div
                key={k}
                className="rounded-sm border border-border bg-background p-2.5 font-mono"
              >
                <div className="text-[10px] text-muted-foreground">{k}</div>
                <div className="mt-0.5 text-xs font-semibold text-foreground">
                  {delta === null ? "N/A" : `${delta >= 0 ? "+" : ""}${delta.toFixed(4)}`}
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
