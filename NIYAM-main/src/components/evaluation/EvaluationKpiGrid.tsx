import { Download } from "lucide-react";

import { getEvaluationExportUrl, type EvaluationRunDetail } from "@/lib/api";
import { cn } from "@/lib/utils";

interface EvaluationKpiGridProps {
  run: EvaluationRunDetail;
}

function formatMetric(
  value: number | boolean | string | null | undefined,
  asPercent = false,
): string {
  if (typeof value !== "number" || Number.isNaN(value)) {
    return "N/A";
  }
  if (asPercent) {
    return `${(value * 100).toFixed(1)}%`;
  }
  return value.toFixed(4);
}

export function EvaluationKpiGrid({ run }: EvaluationKpiGridProps) {
  const m = run.aggregate_metrics;

  const statusTone =
    run.status === "completed"
      ? "border-primary/35 bg-accent text-success"
      : run.status === "partial"
        ? "border-warning/35 bg-gold-soft text-warning"
        : "border-destructive/35 bg-destructive/10 text-destructive";

  const kpiCards = [
    {
      label: "Primary Recall@5",
      value: formatMetric(m["primary_recall_at_5"], true),
      sub: "All expected primaries denominator",
    },
    {
      label: "Primary Recall@8",
      value: formatMetric(m["primary_recall_at_8"], true),
      sub: `MRR: ${formatMetric(m["mrr"])} · nDCG@5: ${formatMetric(m["ndcg_at_5"])}`,
    },
    {
      label: "Answerability Accuracy",
      value: formatMetric(m["answerability_accuracy"], true),
      sub: `Exact ID rate: ${formatMetric(m["exact_identifier_success_rate"], true)}`,
    },
    {
      label: "Correct Refusal Rate",
      value: formatMetric(m["correct_refusal_rate"], true),
      sub: `False refusal: ${formatMetric(m["false_refusal_rate"], true)} · False answer: ${formatMetric(m["false_answer_rate"], true)}`,
    },
    {
      label: "Citation Existence Rate",
      value: formatMetric(m["citation_existence_rate"], true),
      sub:
        m["citation_existence_rate"] === null
          ? "Retrieval-only mode (no LLM citations)"
          : `Invalid citations: ${m["invalid_citation_count"] ?? 0}`,
    },
    {
      label: "Citation Relevance Precision",
      value: formatMetric(m["citation_relevance_precision"], true),
      sub:
        m["citation_primary_recall"] === null
          ? "Requires full-answer or LLM mode"
          : `Primary citation recall: ${formatMetric(m["citation_primary_recall"], true)}`,
    },
    {
      label: "Overall Citation Accuracy (CEHPOINT 80%)",
      value: formatMetric(m["overall_citation_accuracy"], true),
      sub:
        m["overall_citation_accuracy"] === null
          ? "Retrieval-only mode — LLM citation accuracy N/A"
          : `${m["meets_cehpoint_80_target"] ? "MEETS >=80% TARGET" : "BELOW 80% TARGET"} · Unsupported claims: ${m["unsupported_claim_count"] ?? 0}`,
    },
  ];

  return (
    <div className="space-y-4">
      <section className="rounded-sm border border-border bg-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-xs font-semibold text-foreground">{run.run_id}</span>
              <span
                className={cn(
                  "rounded-sm border px-2 py-0.5 font-mono text-[10px] font-medium uppercase",
                  statusTone,
                )}
              >
                {run.status}
              </span>
              <span className="rounded-sm bg-muted px-2 py-0.5 font-mono text-[10px] text-muted-foreground uppercase">
                {run.mode}
              </span>
            </div>
            <div className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 font-mono text-[11px] text-muted-foreground">
              <span>
                Dataset: {run.dataset_id} v{run.dataset_version}
              </span>
              {run.provider && (
                <span>
                  LLM: {run.provider} ({run.model_name || run.gemini_model || "configured"})
                </span>
              )}
              <span>Corpus hash: {run.corpus_hash.slice(0, 12)}</span>
              <span>Started: {new Date(run.started_at).toLocaleString()}</span>
              <span>Completed: {new Date(run.completed_at).toLocaleString()}</span>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <a
              href={getEvaluationExportUrl(run.run_id, "json")}
              className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground hover:bg-muted"
            >
              <Download className="h-3.5 w-3.5" />
              Export JSON
            </a>
            <a
              href={getEvaluationExportUrl(run.run_id, "csv")}
              className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground hover:bg-muted"
            >
              <Download className="h-3.5 w-3.5" />
              Export CSV
            </a>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-sm border border-border bg-background p-3">
            <div className="font-mono text-[10px] text-muted-foreground uppercase">Total Cases</div>
            <div className="mt-1 font-mono text-xl font-semibold text-foreground">
              {run.total_cases}
            </div>
          </div>
          <div className="rounded-sm border border-border bg-background p-3">
            <div className="font-mono text-[10px] text-muted-foreground uppercase">Passed</div>
            <div className="mt-1 font-mono text-xl font-semibold text-success">
              {run.passed_cases}
            </div>
          </div>
          <div className="rounded-sm border border-border bg-background p-3">
            <div className="font-mono text-[10px] text-muted-foreground uppercase">Failed</div>
            <div className="mt-1 font-mono text-xl font-semibold text-destructive">
              {run.failed_cases}
            </div>
          </div>
          <div className="rounded-sm border border-border bg-background p-3">
            <div className="font-mono text-[10px] text-muted-foreground uppercase">
              Execution Errors
            </div>
            <div className="mt-1 font-mono text-xl font-semibold text-warning">
              {run.error_cases}
            </div>
          </div>
          <div className="rounded-sm border border-border bg-background p-3">
            <div className="font-mono text-[10px] text-muted-foreground uppercase">Skipped</div>
            <div className="mt-1 font-mono text-xl font-semibold text-muted-foreground">
              {run.skipped_cases}
            </div>
          </div>
        </div>

        {(run.warnings?.length ?? 0) > 0 && (
          <div className="mt-3 rounded-sm border border-warning/35 bg-gold-soft p-3 text-xs text-warning">
            {run.warnings.join(" · ")}
          </div>
        )}
      </section>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {kpiCards.map((card) => (
          <div key={card.label} className="rounded-sm border border-border bg-card p-4">
            <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
              {card.label}
            </div>
            <div className="mt-1.5 font-serif text-2xl font-semibold text-foreground">
              {card.value}
            </div>
            <div className="mt-1 font-mono text-[11px] text-muted-foreground">{card.sub}</div>
          </div>
        ))}
      </section>
    </div>
  );
}
