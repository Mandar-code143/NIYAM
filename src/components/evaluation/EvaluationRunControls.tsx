import { Loader2, Play, RefreshCw } from "lucide-react";
import { useState, type FormEvent } from "react";

import type { EvaluationDatasetResponse } from "@/lib/api";

interface EvaluationRunControlsProps {
  dataset: EvaluationDatasetResponse | undefined;
  datasetError?: string | null;
  isRunning: boolean;
  isOffline: boolean;
  onStartRun: (payload: {
    mode: "retrieval_only" | "full_answer" | "selected_cases";
    caseIds?: string[];
    includeLlm?: boolean;
  }) => void;
  onRefreshRuns: () => void;
}

export function EvaluationRunControls({
  dataset,
  datasetError = null,
  isRunning,
  isOffline,
  onStartRun,
  onRefreshRuns,
}: EvaluationRunControlsProps) {
  const [mode, setMode] = useState<"retrieval_only" | "full_answer" | "selected_cases">(
    "retrieval_only",
  );
  const [caseInput, setCaseInput] = useState("D3-001,D3-025,D3-040");
  const [includeLlm, setIncludeLlm] = useState(false);
  const [validationMsg, setValidationMsg] = useState<string | null>(null);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    setValidationMsg(null);
    if (isRunning || isOffline) return;

    if (mode === "selected_cases") {
      const parsedIds = caseInput
        .split(",")
        .map((item) => item.trim().toUpperCase())
        .filter(Boolean);
      if (parsedIds.length === 0) {
        setValidationMsg("Enter one or more comma-separated case IDs (e.g. D3-001, D3-025).");
        return;
      }
      onStartRun({ mode, caseIds: parsedIds, includeLlm });
      return;
    }

    onStartRun({ mode });
  };

  return (
    <section className="rounded-sm border border-border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="font-mono text-[10px] tracking-[0.14em] text-primary uppercase">
            Reproducible 40-Question Benchmark Runner
          </div>
          <h2 className="mt-0.5 font-serif text-lg font-semibold text-foreground">
            Execute Official Day 3 Evaluation Suite
          </h2>
          {dataset ? (
            <p className="mt-1 font-mono text-[11px] text-muted-foreground">
              {dataset.dataset_id} v{dataset.dataset_version} · {dataset.total_questions} cases ·
              sha256 {dataset.dataset_sha256.slice(0, 12)}
            </p>
          ) : datasetError ? (
            <p className="mt-1 text-xs text-destructive">
              Evaluation dataset unavailable: {datasetError}
            </p>
          ) : null}
        </div>

        <button
          type="button"
          onClick={onRefreshRuns}
          disabled={isRunning || isOffline}
          className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground hover:bg-muted disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh history
        </button>
      </div>

      <form onSubmit={handleSubmit} className="mt-4 space-y-3">
        <div className="grid gap-3 md:grid-cols-12 md:items-end">
          <div className="md:col-span-4">
            <label
              htmlFor="eval-mode-select"
              className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
            >
              Evaluation Mode
            </label>
            <select
              id="eval-mode-select"
              value={mode}
              disabled={isRunning || isOffline}
              onChange={(e) => {
                setValidationMsg(null);
                setMode(e.target.value as "retrieval_only" | "full_answer" | "selected_cases");
              }}
              className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
            >
              <option value="retrieval_only">Retrieval-only (Hybrid RRF, zero LLM quota)</option>
              <option value="selected_cases">Selected case IDs (subset run)</option>
              <option value="full_answer">Full answer generation (uses Gemini API quota)</option>
            </select>
          </div>

          {mode === "selected_cases" && (
            <>
              <div className="md:col-span-5">
                <label
                  htmlFor="eval-case-ids"
                  className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
                >
                  Case IDs (comma-separated)
                </label>
                <input
                  id="eval-case-ids"
                  type="text"
                  value={caseInput}
                  maxLength={400}
                  disabled={isRunning || isOffline}
                  onChange={(e) => setCaseInput(e.target.value)}
                  placeholder="D3-001,D3-025,D3-040"
                  className="mt-1 h-9 w-full rounded-sm border border-border-strong bg-background px-3 font-mono text-xs text-foreground focus:border-primary focus:outline-none"
                />
              </div>
              <div className="flex items-center gap-2 pb-2 md:col-span-3">
                <input
                  id="eval-include-llm"
                  type="checkbox"
                  checked={includeLlm}
                  disabled={isRunning || isOffline}
                  onChange={(e) => setIncludeLlm(e.target.checked)}
                  className="h-4 w-4 accent-primary"
                />
                <label htmlFor="eval-include-llm" className="text-xs text-foreground">
                  Include Gemini answer check
                </label>
              </div>
            </>
          )}

          <div
            className={
              mode === "selected_cases" ? "md:col-span-12" : "md:col-span-8 flex justify-end"
            }
          >
            <button
              type="submit"
              disabled={isRunning || isOffline || Boolean(datasetError)}
              className="inline-flex h-9 items-center gap-2 rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-50"
            >
              {isRunning ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  <span>Running evaluation…</span>
                </>
              ) : (
                <>
                  <Play className="h-3.5 w-3.5" />
                  <span>Start evaluation run</span>
                </>
              )}
            </button>
          </div>
        </div>

        {mode === "full_answer" && (
          <p className="rounded-sm border border-warning/35 bg-gold-soft px-3 py-2 text-xs text-warning">
            Full-answer mode invokes the configured LLM provider across all non-refused cases
            (consuming API quota) and isolates evaluation outputs from your personal research
            threads. Rate limits or API errors are recorded separately as execution errors.
          </p>
        )}

        {validationMsg && (
          <p className="rounded-sm border border-destructive/30 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            {validationMsg}
          </p>
        )}
      </form>
    </section>
  );
}
