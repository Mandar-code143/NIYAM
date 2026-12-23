import { ArrowUpRight, Compass, Pin } from "lucide-react";

import type { ClosestSectionResponse } from "@/lib/api";

interface ClosestProvisionsProps {
  items: ClosestSectionResponse[];
  onInspectSection: (sectionId: string) => void;
  onPinSuggestion?: ((sectionId: string) => void) | undefined;
  pinnedSectionIds?: Set<string> | undefined;
}

export function ClosestProvisions({
  items,
  onInspectSection,
  onPinSuggestion,
  pinnedSectionIds,
}: ClosestProvisionsProps) {
  if (items.length === 0) return null;

  return (
    <div className="mt-5 border-t border-border pt-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="inline-flex items-center gap-1.5 font-mono text-[11px] font-medium tracking-[0.14em] text-muted-foreground uppercase">
          <Compass className="h-3.5 w-3.5 text-warning" />
          Closest Relevant Provisions
        </div>
        <span className="rounded-sm border border-warning/30 bg-gold-soft px-2 py-0.5 font-mono text-[10px] text-warning">
          Suggested provisions — not verified support for an answer
        </span>
      </div>

      <div className="mt-3 space-y-2.5">
        {items.map((item) => {
          const pageLabel =
            item.page_start === item.page_end
              ? `p. ${item.page_start}`
              : `pp. ${item.page_start}–${item.page_end}`;

          return (
            <div
              key={item.section_id}
              className="flex flex-wrap items-start justify-between gap-3 rounded-sm border border-border bg-background p-3.5"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-medium text-primary">
                    {item.section_id}
                  </span>
                  <span className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                    {item.provision_type} {item.provision_number} · {pageLabel}
                  </span>
                  {item.match_channels.map((ch) => (
                    <span
                      key={ch}
                      className="rounded-sm bg-gold-soft px-1.5 py-0.5 font-mono text-[10px] text-warning"
                    >
                      {ch}
                    </span>
                  ))}
                </div>
                <div className="mt-1 text-xs font-medium text-foreground">
                  {item.document_title}
                  {item.heading ? ` — ${item.heading}` : ""}
                </div>
                {item.reason && (
                  <div className="mt-0.5 text-[11px] text-muted-foreground">
                    Matched via: {item.reason}
                  </div>
                )}
              </div>

              <div className="flex shrink-0 items-center gap-1.5">
                {onPinSuggestion && (
                  <button
                    type="button"
                    disabled={Boolean(pinnedSectionIds?.has(item.section_id))}
                    onClick={() => onPinSuggestion(item.section_id)}
                    className="inline-flex items-center gap-1 rounded-sm border border-warning/35 bg-gold-soft px-2 py-1 font-mono text-[11px] text-warning transition-colors hover:bg-warning/15 disabled:opacity-60"
                  >
                    <Pin className="h-3 w-3" />
                    {pinnedSectionIds?.has(item.section_id) ? "Pinned" : "Pin suggestion"}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => onInspectSection(item.section_id)}
                  className="inline-flex shrink-0 items-center gap-1 rounded-sm border border-border bg-card px-2.5 py-1 font-mono text-[11px] text-foreground transition-colors hover:border-primary/40 hover:bg-accent"
                >
                  <span>Open provision</span>
                  <ArrowUpRight className="h-3 w-3" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
