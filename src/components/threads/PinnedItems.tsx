import { Link } from "@tanstack/react-router";
import { AlertTriangle, ArrowUpRight, BookOpen, MessageSquare, Pin, Trash2 } from "lucide-react";

import type { ThreadPinResponse } from "@/lib/api";

interface PinnedItemsProps {
  pins: ThreadPinResponse[];
  errorMessage?: string | null;
  onInspectSection: (sectionId: string) => void;
  onUnpin: (pinId: string) => void;
  unpinningId?: string | null;
}

export function PinnedItems({
  pins,
  errorMessage,
  onInspectSection,
  onUnpin,
  unpinningId,
}: PinnedItemsProps) {
  return (
    <section
      aria-label="Pinned research items"
      className="rounded-sm border border-border bg-card p-5"
    >
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <Pin className="h-4 w-4 text-primary" strokeWidth={1.75} />
          <h2 className="font-serif text-lg font-medium text-foreground">
            Pinned Reference Material
          </h2>
        </div>
        <span className="font-mono text-xs text-muted-foreground">{pins.length} pinned</span>
      </div>

      {errorMessage && (
        <div className="mt-3 rounded-sm border border-destructive/30 bg-destructive/10 p-2.5 text-xs text-destructive">
          {errorMessage}
        </div>
      )}

      {pins.length === 0 ? (
        <div className="py-8 text-center">
          <p className="text-xs font-medium text-foreground">No pinned answers or provisions yet</p>
          <p className="mx-auto mt-1 max-w-xs text-[11px] leading-relaxed text-muted-foreground">
            Pin answers or statutory sections from this thread—or from the Statutory Library—to keep
            key references attached to your research note.
          </p>
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {pins.map((pin) => {
            const isSection = pin.target_type === "section";
            const pageLabel =
              pin.page_start && pin.page_end
                ? pin.page_start === pin.page_end
                  ? `p. ${pin.page_start}`
                  : `pp. ${pin.page_start}–${pin.page_end}`
                : null;

            return (
              <div key={pin.id} className="rounded-sm border border-border bg-background p-3.5">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="inline-flex items-center gap-1 rounded-sm bg-accent px-2 py-0.5 font-mono text-[10px] font-medium text-accent-foreground uppercase">
                      {isSection ? (
                        <BookOpen className="h-3 w-3" />
                      ) : (
                        <MessageSquare className="h-3 w-3" />
                      )}
                      {isSection ? "Statutory Provision" : "Saved Answer"}
                    </span>

                    {pin.suggestion_only && (
                      <span className="inline-flex items-center gap-1 rounded-sm border border-warning/35 bg-gold-soft px-1.5 py-0.5 font-mono text-[10px] text-warning">
                        <AlertTriangle className="h-2.5 w-2.5" />
                        Suggestion only (unverified)
                      </span>
                    )}
                  </div>

                  <button
                    type="button"
                    disabled={unpinningId === pin.id}
                    onClick={() => onUnpin(pin.id)}
                    aria-label={`Unpin ${pin.title}`}
                    className="inline-flex items-center gap-1 rounded-sm border border-border bg-card px-2 py-0.5 font-mono text-[10px] text-muted-foreground transition-colors hover:border-destructive/40 hover:text-destructive disabled:opacity-50"
                  >
                    <Trash2 className="h-3 w-3" />
                    Unpin
                  </button>
                </div>

                <div className="mt-2 text-xs font-semibold text-foreground">{pin.title}</div>

                {(pin.canonical_citation || pageLabel) && (
                  <div className="mt-0.5 font-mono text-[11px] text-primary">
                    {pin.canonical_citation ||
                      `${pin.document_title ?? pin.document_id ?? ""} ${pageLabel ? `(${pageLabel})` : ""}`}
                  </div>
                )}

                {pin.note && (
                  <div className="mt-1.5 rounded-sm border border-border bg-card px-2.5 py-1.5 text-[11px] text-foreground">
                    Note: {pin.note}
                  </div>
                )}

                {pin.excerpt && (
                  <p className="mt-1.5 line-clamp-3 text-[11px] leading-relaxed text-muted-foreground">
                    {pin.excerpt}
                  </p>
                )}

                {isSection && pin.section_id && (
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onInspectSection(pin.section_id!)}
                      className="inline-flex items-center gap-1 font-mono text-[11px] text-primary hover:underline"
                    >
                      Inspect stored text
                      <ArrowUpRight className="h-3 w-3" />
                    </button>

                    <Link
                      to="/sources"
                      search={{
                        documentId: pin.document_id ?? undefined,
                        sectionId: pin.section_id,
                      }}
                      className="font-mono text-[11px] text-muted-foreground hover:text-foreground hover:underline"
                    >
                      Open in library
                    </Link>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
