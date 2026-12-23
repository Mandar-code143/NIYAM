import { ShieldAlert } from "lucide-react";

import type { ResearchResponse } from "@/lib/api";
import { ClosestProvisions } from "./ClosestProvisions";
import { RetrievalTrace } from "./RetrievalTrace";

interface RefusalPanelProps {
  result: ResearchResponse;
  onInspectSection: (sectionId: string) => void;
  onPinSuggestion?: ((sectionId: string) => void) | undefined;
  pinnedSectionIds?: Set<string> | undefined;
}

const REASON_LABELS: Record<string, string> = {
  out_of_scope: "Outside supported statutory scope",
  no_evidence: "No matching statutory evidence found",
  insufficient_evidence: "Insufficient statutory evidence",
  ambiguous_provision: "Ambiguous provision identifier across multiple laws",
  citation_validation_failed: "Citation verification failed",
  retrieval_unavailable: "Retrieval service unavailable",
  generation_unavailable: "LLM generation unavailable",
  llm_not_configured: "Gemini API key not configured",
  generation_error: "LLM generation error",
};

export function RefusalPanel({
  result,
  onInspectSection,
  onPinSuggestion,
  pinnedSectionIds,
}: RefusalPanelProps) {
  const reasonCode =
    result.refusal_reason ?? String(result.processing["status"] ?? "insufficient_evidence");
  const reasonHeading = REASON_LABELS[reasonCode] ?? "Insufficient evidence to answer reliably";
  const closest = result.closest_sections ?? [];

  return (
    <article className="rounded-sm border border-border bg-card p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <span className="inline-flex items-center gap-1.5 rounded-sm border border-warning/35 bg-gold-soft px-2.5 py-1 font-mono text-[11px] font-medium text-warning">
          <ShieldAlert className="h-3.5 w-3.5" />
          Refusal · {reasonHeading}
        </span>
        <span className="font-mono text-[11px] text-muted-foreground">
          {new Date(result.created_at).toLocaleString()}
        </span>
      </div>

      <h3 className="mt-4 font-serif text-lg font-medium text-foreground">
        NIYAM could not identify sufficient statutory evidence to answer this question reliably.
      </h3>

      <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
        {result.refusal_message || result.answer}
      </p>

      <div className="mt-3 font-mono text-[11px] text-muted-foreground">
        Refusal reason code: <span className="text-foreground">{reasonCode}</span>
      </div>

      <ClosestProvisions
        items={closest}
        onInspectSection={onInspectSection}
        onPinSuggestion={onPinSuggestion}
        pinnedSectionIds={pinnedSectionIds}
      />
      <RetrievalTrace retrieval={result.retrieval} />
    </article>
  );
}
