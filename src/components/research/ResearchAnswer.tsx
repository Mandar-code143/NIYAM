import { AlertTriangle, Check, CheckCircle2, Copy, Info, ShieldAlert } from "lucide-react";
import { useState } from "react";

import { CitationBadge } from "@/components/evidence/CitationBadge";
import type { CitationResponse, ResearchResponse } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ResearchAnswerProps {
  result: ResearchResponse;
  onSelectCitation: (sectionId: string, verificationStatus?: string) => void;
}

export function ResearchAnswer({ result, onSelectCitation }: ResearchAnswerProps) {
  const [copied, setCopied] = useState(false);

  const citationById = new Map<string, CitationResponse>(
    result.citations.map((c) => [c.section_id, c]),
  );

  const processingStatus = String(result.processing["status"] ?? "unknown");
  const modelName =
    typeof result.processing["model"] === "string" ? result.processing["model"] : null;

  const handleCopy = async () => {
    const refs = result.citations
      .map(
        (c) =>
          `- ${c.document_title}, ${c.provision_number}${
            c.heading ? ` (${c.heading})` : ""
          } [${c.section_id}, pp. ${c.page_start}-${c.page_end}]`,
      )
      .join("\n");
    const content = `${result.answer}${refs ? `\n\nVerified References:\n${refs}` : ""}`;
    await navigator.clipboard.writeText(content);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  const formattedTime = new Date(result.created_at).toLocaleString();

  return (
    <article className="rounded-sm border border-border bg-card p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div className="flex flex-wrap items-center gap-2">
          {result.answerable ? (
            <span className="inline-flex items-center gap-1.5 rounded-sm border border-primary/30 bg-accent px-2.5 py-1 font-mono text-[11px] font-medium text-success">
              <CheckCircle2 className="h-3.5 w-3.5" />
              Answerable · {result.citations.length} source reference
              {result.citations.length === 1 ? "" : "s"} verified
            </span>
          ) : processingStatus === "llm_not_configured" ? (
            <span className="inline-flex items-center gap-1.5 rounded-sm border border-warning/35 bg-gold-soft px-2.5 py-1 font-mono text-[11px] font-medium text-warning">
              <AlertTriangle className="h-3.5 w-3.5" />
              LLM not configured · Evidence retrieved
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 rounded-sm border border-destructive/30 bg-destructive/10 px-2.5 py-1 font-mono text-[11px] font-medium text-destructive">
              <ShieldAlert className="h-3.5 w-3.5" />
              Not answerable ({processingStatus})
            </span>
          )}

          {modelName && (
            <span className="rounded-sm bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
              {modelName}
            </span>
          )}
        </div>

        <div className="flex items-center gap-3">
          <span className="font-mono text-[11px] text-muted-foreground">{formattedTime}</span>
          <button
            type="button"
            onClick={() => void handleCopy()}
            className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-foreground transition-colors hover:bg-muted"
          >
            {copied ? <Check className="h-3 w-3 text-success" /> : <Copy className="h-3 w-3" />}
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
      </div>

      <div className="mt-5 font-serif text-[17px] leading-[1.7] whitespace-pre-wrap text-foreground">
        {result.answer}
      </div>

      {result.refusal_reason && (
        <div className="mt-4 flex items-start gap-2.5 rounded-sm border border-warning/30 bg-gold-soft p-3.5 text-xs leading-relaxed text-warning">
          <Info className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <span className="font-semibold">Status note: </span>
            {result.refusal_reason}
          </div>
        </div>
      )}

      {result.claims.length > 0 && (
        <div className="mt-6 border-t border-border pt-5">
          <div className="font-mono text-[11px] font-medium tracking-[0.14em] text-muted-foreground uppercase">
            Claim-Level Statutory Traceability
          </div>
          <ul className="mt-3 space-y-3">
            {result.claims.map((claim, idx) => (
              <li
                key={idx}
                className="rounded-sm border border-border bg-background p-3.5 text-sm leading-relaxed text-foreground"
              >
                <p>{claim.text}</p>
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  {claim.citation_ids.length > 0 ? (
                    claim.citation_ids.map((cid) => {
                      const cit = citationById.get(cid);
                      const label = cit ? `${cit.document_id} · ${cit.provision_number}` : cid;
                      return (
                        <CitationBadge
                          key={cid}
                          sectionId={cid}
                          label={label}
                          verificationStatus={cit?.verification_status ?? "verification_incomplete"}
                          onClick={() => onSelectCitation(cid, cit?.verification_status)}
                        />
                      );
                    })
                  ) : (
                    <span className="font-mono text-[11px] text-warning">
                      No verified citation attached to this claim
                    </span>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}

      {result.citations.length > 0 && (
        <div className="mt-6 border-t border-border pt-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="font-mono text-[11px] font-medium tracking-[0.14em] text-muted-foreground uppercase">
              Verified Source References
            </div>
            <span className="text-[11px] text-muted-foreground">
              Verification confirms each identifier maps to stored statutory text
            </span>
          </div>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {result.citations.map((cit) => (
              <button
                key={cit.section_id}
                type="button"
                onClick={() => onSelectCitation(cit.section_id, cit.verification_status)}
                className={cn(
                  "flex flex-col items-start rounded-sm border border-border bg-background p-3 text-left transition-colors hover:border-primary/40 hover:bg-accent",
                )}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="font-mono text-xs font-medium text-primary">
                    {cit.section_id}
                  </span>
                  <span className="inline-flex items-center gap-1 font-mono text-[10px] text-success">
                    <CheckCircle2 className="h-3 w-3" />
                    Source reference verified
                  </span>
                </div>
                <div className="mt-1 text-xs font-medium text-foreground">{cit.document_title}</div>
                <div className="mt-0.5 text-xs text-muted-foreground">
                  Provision {cit.provision_number}
                  {cit.heading ? ` · ${cit.heading}` : ""} ·{" "}
                  {cit.page_start === cit.page_end
                    ? `p. ${cit.page_start}`
                    : `pp. ${cit.page_start}–${cit.page_end}`}
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </article>
  );
}
