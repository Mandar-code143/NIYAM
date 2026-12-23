import { useState } from "react";

import type { EvaluationCaseResult } from "@/lib/api";
import { cn } from "@/lib/utils";

interface EvaluationCaseTableProps {
  cases: EvaluationCaseResult[];
  selectedCaseId: string | null;
  onSelectCase: (caseId: string) => void;
}

export function EvaluationCaseTable({
  cases,
  selectedCaseId,
  onSelectCase,
}: EvaluationCaseTableProps) {
  const [outcomeFilter, setOutcomeFilter] = useState<"all" | "passed" | "failed" | "error">("all");
  const [categoryFilter, setCategoryFilter] = useState("all");

  const categories = Array.from(new Set(cases.map((c) => c.category)));
  const filtered = cases.filter((c) => {
    if (outcomeFilter !== "all" && c.outcome !== outcomeFilter) return false;
    if (categoryFilter !== "all" && c.category !== categoryFilter) return false;
    return true;
  });

  return (
    <section className="rounded-sm border border-border bg-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
        <div>
          <h2 className="font-serif text-lg font-medium text-foreground">
            Per-Case Evaluation Results ({filtered.length}/{cases.length})
          </h2>
          <p className="text-xs text-muted-foreground">
            Select any row to inspect retrieved channels, citations, and execution trace.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Filter evaluation cases by outcome"
            value={outcomeFilter}
            onChange={(e) =>
              setOutcomeFilter(e.target.value as "all" | "passed" | "failed" | "error")
            }
            className="h-8 rounded-sm border border-border-strong bg-background px-2.5 text-xs text-foreground"
          >
            <option value="all">All outcomes</option>
            <option value="passed">Passed</option>
            <option value="failed">Failed</option>
            <option value="error">Errors</option>
          </select>

          <select
            aria-label="Filter evaluation cases by category"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="h-8 rounded-sm border border-border-strong bg-background px-2.5 text-xs text-foreground"
          >
            <option value="all">All categories</option>
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="py-10 text-center text-xs text-muted-foreground">
          No evaluation cases match the active filters.
        </div>
      ) : (
        <div className="mt-3 max-h-[460px] overflow-auto rounded-sm border border-border">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 bg-muted/90 font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
              <tr>
                <th className="border-b border-border px-3 py-2">Case</th>
                <th className="border-b border-border px-3 py-2">Category</th>
                <th className="border-b border-border px-3 py-2">Difficulty</th>
                <th className="border-b border-border px-3 py-2">Exp / Act Ans</th>
                <th className="border-b border-border px-3 py-2">Expected Primaries</th>
                <th className="border-b border-border px-3 py-2">Retrieved Primaries</th>
                <th className="border-b border-border px-3 py-2">Citation Validity</th>
                <th className="border-b border-border px-3 py-2">Refusal</th>
                <th className="border-b border-border px-3 py-2">Outcome</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-background">
              {filtered.map((item) => {
                const selected = item.case_id === selectedCaseId;
                const retrievedPrim = item.retrieval_metrics?.primary_provisions_retrieved ?? [];
                const citSummary = item.citation_metrics
                  ? `${item.citation_metrics.valid_citation_count} ok / ${item.citation_metrics.invalid_citation_count} bad`
                  : "N/A";
                const outcomeTone =
                  item.outcome === "passed"
                    ? "bg-accent text-success"
                    : item.outcome === "error"
                      ? "bg-gold-soft text-warning"
                      : "bg-destructive/10 text-destructive";

                return (
                  <tr
                    key={item.case_id}
                    onClick={() => onSelectCase(item.case_id)}
                    className={cn(
                      "cursor-pointer transition-colors hover:bg-accent/50",
                      selected && "bg-accent",
                    )}
                  >
                    <td className="px-3 py-2 font-mono font-medium text-primary">{item.case_id}</td>
                    <td className="px-3 py-2 font-mono text-[11px]">{item.category}</td>
                    <td className="px-3 py-2 font-mono text-[11px]">{item.difficulty}</td>
                    <td className="px-3 py-2 font-mono text-[11px]">
                      {String(item.expected_answerable)} /{" "}
                      {item.actual_answerable === null ? "err" : String(item.actual_answerable)}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px]">
                      {item.expected_primary_section_ids.join(", ") || "—"}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px]">
                      {retrievedPrim.join(", ") || "—"}
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px]">{citSummary}</td>
                    <td className="px-3 py-2 font-mono text-[11px]">
                      {item.actual_refusal_reason || "—"}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className={cn(
                          "rounded-sm px-1.5 py-0.5 font-mono text-[10px] font-medium uppercase",
                          outcomeTone,
                        )}
                      >
                        {item.outcome}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
