import { ChevronDown, ChevronRight, Cpu } from "lucide-react";
import { useState } from "react";

interface RetrievalTraceProps {
  retrieval: Record<string, unknown>;
}

const CHANNEL_LABELS: Record<string, string> = {
  exact_identifier: "Exact identifier",
  fts5: "Keyword search (FTS5)",
  sqlite_fts5: "Keyword search (FTS5)",
  lexical_fallback: "Keyword fallback",
  semantic: "Semantic search",
  rrf: "RRF fusion",
};

export function RetrievalTrace({ retrieval }: RetrievalTraceProps) {
  const [open, setOpen] = useState(false);

  const methodsUsed = Array.isArray(retrieval["methods_used"])
    ? retrieval["methods_used"].map((m) => String(m))
    : [];
  const evidenceCount =
    typeof retrieval["evidence_count"] === "number" ? retrieval["evidence_count"] : 0;
  const candidateCount =
    typeof retrieval["candidate_count"] === "number" ? retrieval["candidate_count"] : null;
  const embeddingModel =
    typeof retrieval["embedding_model"] === "string" ? retrieval["embedding_model"] : null;
  const degradedMode = Boolean(retrieval["degraded_mode"]);
  const degradedReasons = Array.isArray(retrieval["degraded_reasons"])
    ? retrieval["degraded_reasons"].map((r) => String(r))
    : [];
  const timings =
    retrieval["timings_ms"] && typeof retrieval["timings_ms"] === "object"
      ? (retrieval["timings_ms"] as Record<string, unknown>)
      : null;

  return (
    <div className="mt-5 border-t border-border pt-4">
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex w-full items-center justify-between text-left text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
        aria-expanded={open}
      >
        <span className="inline-flex items-center gap-1.5 font-mono text-[11px] tracking-[0.12em] uppercase">
          <Cpu className="h-3.5 w-3.5 text-primary" />
          Retrieval details
          {degradedMode && (
            <span className="rounded-sm bg-gold-soft px-1.5 py-0.5 text-[10px] text-warning">
              degraded mode
            </span>
          )}
        </span>
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
      </button>

      {open && (
        <div className="mt-3 space-y-3 rounded-sm border border-border bg-background p-3.5 text-xs">
          <div className="flex flex-wrap gap-1.5">
            {methodsUsed.length > 0 ? (
              methodsUsed.map((m) => (
                <span
                  key={m}
                  className="rounded-sm border border-border bg-card px-2 py-0.5 font-mono text-[11px] text-foreground"
                >
                  {CHANNEL_LABELS[m] ?? m}
                </span>
              ))
            ) : (
              <span className="font-mono text-[11px] text-muted-foreground">
                No retrieval channels executed
              </span>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <div className="font-mono text-[10px] text-muted-foreground uppercase">
                Final Evidence
              </div>
              <div className="mt-0.5 font-mono text-foreground">{evidenceCount}</div>
            </div>
            {candidateCount !== null && (
              <div>
                <div className="font-mono text-[10px] text-muted-foreground uppercase">
                  Candidates Fused
                </div>
                <div className="mt-0.5 font-mono text-foreground">{candidateCount}</div>
              </div>
            )}
            {embeddingModel && (
              <div className="col-span-2">
                <div className="font-mono text-[10px] text-muted-foreground uppercase">
                  Embedding Model
                </div>
                <div className="mt-0.5 truncate font-mono text-foreground">{embeddingModel}</div>
              </div>
            )}
          </div>

          {timings && typeof timings["total_retrieval"] === "number" && (
            <div className="font-mono text-[11px] text-muted-foreground">
              Total retrieval: {timings["total_retrieval"]} ms
              {typeof timings["lexical_search"] === "number"
                ? ` · FTS5: ${timings["lexical_search"]} ms`
                : ""}
              {typeof timings["semantic_search"] === "number"
                ? ` · Semantic: ${timings["semantic_search"]} ms`
                : ""}
            </div>
          )}

          {degradedMode && degradedReasons.length > 0 && (
            <div className="rounded-sm border border-warning/30 bg-gold-soft p-2.5 text-[11px] text-warning">
              {degradedReasons.join(" · ")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
