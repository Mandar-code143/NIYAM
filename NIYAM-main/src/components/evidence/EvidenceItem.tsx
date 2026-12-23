import { ArrowUpRight } from "lucide-react";

import type { EvidenceResponse } from "@/lib/api";
import { SourceExcerpt } from "./SourceExcerpt";

interface EvidenceItemProps {
  item: EvidenceResponse;
  documentTitle?: string;
  onInspect: (sectionId: string) => void;
}

export function EvidenceItem({ item, documentTitle, onInspect }: EvidenceItemProps) {
  const pageLabel =
    item.page_start === item.page_end
      ? `p. ${item.page_start}`
      : `pp. ${item.page_start}–${item.page_end}`;

  const channels =
    item.contributing_channels && item.contributing_channels.length > 0
      ? item.contributing_channels
      : [item.retrieval_method];

  return (
    <article className="rounded-sm border border-border bg-card p-4 transition-colors hover:border-border-strong">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            {item.fused_rank !== undefined && item.fused_rank !== null && (
              <span className="rounded-sm bg-primary/10 px-1.5 py-0.5 font-mono text-[10px] font-medium text-primary">
                #{item.fused_rank}
              </span>
            )}
            <span className="font-mono text-xs font-medium text-primary">{item.section_id}</span>
            {item.chunk_id && (
              <span className="font-mono text-[10px] text-muted-foreground">({item.chunk_id})</span>
            )}
            <span className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
              {pageLabel}
            </span>
            {channels.map((ch) => (
              <span
                key={ch}
                className="rounded-sm bg-gold-soft px-1.5 py-0.5 font-mono text-[10px] text-warning"
              >
                {ch}
              </span>
            ))}
          </div>
          {documentTitle && (
            <p className="mt-1 text-xs font-medium text-muted-foreground">{documentTitle}</p>
          )}
          <h3 className="mt-1 font-serif text-base font-medium text-foreground">
            {item.provision_number}
            {item.heading ? ` — ${item.heading}` : ""}
          </h3>
        </div>

        <button
          type="button"
          onClick={() => onInspect(item.section_id)}
          className="inline-flex shrink-0 items-center gap-1 rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-foreground transition-colors hover:border-primary/40 hover:bg-accent"
        >
          <span>Inspect</span>
          <ArrowUpRight className="h-3 w-3" />
        </button>
      </div>

      <div className="mt-3">
        <SourceExcerpt text={item.text} maxChars={280} />
      </div>
    </article>
  );
}
