import type { EvaluationCaseResult } from "@/lib/api";

interface EvaluationCaseInspectorProps {
  caseItem: EvaluationCaseResult | null;
}

export function EvaluationCaseInspector({ caseItem }: EvaluationCaseInspectorProps) {
  if (!caseItem) {
    return (
      <section className="rounded-sm border border-border bg-card p-6 text-center text-xs text-muted-foreground">
        Select a case row above to inspect retrieved RRF ranks, channel scores, citations, and
        refusal diagnostics.
      </section>
    );
  }

  const missed = caseItem.retrieval_metrics?.primary_provisions_missed ?? [];

  return (
    <section className="space-y-4 rounded-sm border border-border bg-card p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-sm bg-muted px-2 py-0.5 font-mono text-xs font-semibold text-primary">
            {caseItem.case_id}
          </span>
          <span className="font-mono text-xs text-muted-foreground">
            {caseItem.category} · {caseItem.difficulty}
          </span>
        </div>
        <span className="font-mono text-xs text-muted-foreground">
          {caseItem.elapsed_ms.toFixed(1)} ms · {caseItem.execution_status}
        </span>
      </div>

      <div>
        <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
          Question
        </div>
        <p className="mt-1 font-serif text-base font-medium text-foreground">{caseItem.question}</p>
      </div>

      {caseItem.error && (
        <div className="rounded-sm border border-destructive/35 bg-destructive/10 p-3 text-xs text-destructive">
          Execution Error: {caseItem.error}
        </div>
      )}

      <div className="grid gap-3 text-xs sm:grid-cols-3">
        <div className="rounded-sm border border-border bg-background p-3">
          <div className="font-mono text-[10px] text-muted-foreground uppercase">
            Expected Primaries
          </div>
          <div className="mt-1 font-mono text-[11px] text-foreground">
            {caseItem.expected_primary_section_ids.join(", ") || "None (Refusal expected)"}
          </div>
        </div>

        <div className="rounded-sm border border-border bg-background p-3">
          <div className="font-mono text-[10px] text-muted-foreground uppercase">
            Accepted Secondaries
          </div>
          <div className="mt-1 font-mono text-[11px] text-foreground">
            {caseItem.accepted_secondary_section_ids.join(", ") || "None"}
          </div>
        </div>

        <div className="rounded-sm border border-border bg-background p-3">
          <div className="font-mono text-[10px] text-muted-foreground uppercase">
            Missed Primaries (@8)
          </div>
          <div className="mt-1 font-mono text-[11px] text-destructive">
            {missed.length > 0 ? missed.join(", ") : "None"}
          </div>
        </div>
      </div>

      <div>
        <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
          Recorded Output / Refusal
        </div>
        <p className="mt-1 rounded-sm border border-border bg-background p-3 text-xs leading-relaxed whitespace-pre-wrap text-foreground">
          {caseItem.actual_answer || "No output recorded."}
        </p>
      </div>

      {caseItem.retrieved_evidence.length > 0 && (
        <div>
          <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
            Ranked RRF Evidence ({caseItem.retrieved_evidence.length})
          </div>
          <div className="mt-2 space-y-1.5">
            {caseItem.retrieved_evidence.map((ev) => (
              <div
                key={ev.chunk_id || `${ev.section_id}-${ev.fused_rank}`}
                className="flex flex-wrap items-center justify-between gap-2 rounded-sm border border-border bg-background px-3 py-2 font-mono text-[11px]"
              >
                <div>
                  <span className="font-semibold text-primary">#{ev.fused_rank}</span>{" "}
                  <span className="font-medium text-foreground">{ev.section_id}</span>{" "}
                  <span className="text-muted-foreground">
                    (pp. {ev.page_start}–{ev.page_end})
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-2 text-[10px] text-muted-foreground">
                  <span>RRF={ev.rrf_score.toFixed(5)}</span>
                  <span>channels={ev.contributing_channels.join("+")}</span>
                  <span>ranks={JSON.stringify(ev.channel_ranks)}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {caseItem.verified_citations.length > 0 && (
        <div>
          <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
            Verified Citations ({caseItem.verified_citations.length})
          </div>
          <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-success">
            {caseItem.verified_citations.map((cit) => (
              <li key={cit.section_id}>
                {cit.canonical_citation || cit.section_id} ({cit.verification_status})
              </li>
            ))}
          </ul>
        </div>
      )}

      {caseItem.rejected_citations.length > 0 && (
        <div>
          <div className="font-mono text-[10px] tracking-wider text-destructive uppercase">
            Rejected Citations ({caseItem.rejected_citations.length})
          </div>
          <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-destructive">
            {caseItem.rejected_citations.map((rej, idx) => (
              <li key={idx}>
                {rej.section_id || "unknown"}: {rej.reason || rej.status}
              </li>
            ))}
          </ul>
        </div>
      )}

      {caseItem.claims.length > 0 && (
        <div>
          <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
            Claim Verification ({caseItem.claims.filter((c) => !c.supported).length} unsupported /{" "}
            {caseItem.claims.length} total)
          </div>
          <ul className="mt-1.5 space-y-1 text-xs">
            {caseItem.claims.map((cl, idx) => (
              <li
                key={idx}
                className={`rounded-sm border px-2.5 py-1.5 ${
                  cl.supported
                    ? "border-border bg-background text-foreground"
                    : "border-warning/35 bg-gold-soft text-warning"
                }`}
              >
                <span className="font-mono text-[10px] uppercase">
                  [{cl.supported ? "supported" : "unsupported"}]
                </span>{" "}
                {cl.text}{" "}
                <span className="font-mono text-[10px] text-muted-foreground">
                  ({cl.citation_ids.join(", ") || "no verified citations"})
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
