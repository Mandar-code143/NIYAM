import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BookOpen,
  Check,
  Copy,
  ExternalLink,
  FileText,
  Loader2,
  Maximize2,
  Pin,
} from "lucide-react";
import { useState } from "react";

import { getSectionDetail, type SectionDetail } from "@/lib/api";

interface ProvisionDetailPanelProps {
  sectionId: string | null;
  onOpenDrawer?: ((sectionId: string) => void) | undefined;
  onPinSection?: ((detail: SectionDetail) => void) | undefined;
  isPinned?: boolean;
  isPinBusy?: boolean;
}

export function ProvisionDetailPanel({
  sectionId,
  onOpenDrawer,
  onPinSection,
  isPinned = false,
  isPinBusy = false,
}: ProvisionDetailPanelProps) {
  const [copied, setCopied] = useState(false);

  const detailQuery = useQuery({
    queryKey: ["section-detail", sectionId],
    queryFn: ({ signal }) => getSectionDetail(sectionId!, signal),
    enabled: Boolean(sectionId),
    retry: false,
  });

  if (!sectionId) {
    return (
      <section className="rounded-sm border border-border bg-card p-8 text-center">
        <BookOpen className="mx-auto h-7 w-7 text-muted-foreground/70" strokeWidth={1.5} />
        <h3 className="mt-3 font-serif text-lg font-medium text-foreground">
          Select a statutory provision
        </h3>
        <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
          Expand a chapter, rule group, or schedule in the tree—or search across all four
          instruments—to inspect authoritative statutory text, hierarchy, page numbers, and
          canonical citation metadata.
        </p>
      </section>
    );
  }

  const detail = detailQuery.data;

  const handleCopyCitation = async () => {
    if (!detail) return;
    const citationLabel =
      detail.canonical_citation ||
      `[${detail.document_title}, ${detail.provision_type} ${detail.provision_number}, PDF ${
        detail.page_start === detail.page_end
          ? `p. ${detail.page_start}`
          : `pp. ${detail.page_start}–${detail.page_end}`
      }]`;
    await navigator.clipboard.writeText(`${citationLabel} — ${detail.official_url}`);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <section
      aria-label="Selected statutory provision detail"
      className="rounded-sm border border-border bg-card p-5"
    >
      {detailQuery.isPending ? (
        <div className="flex items-center justify-center gap-2 py-16 text-xs text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          <span>Loading stored statutory provision…</span>
        </div>
      ) : detailQuery.isError ? (
        <div className="rounded-sm border border-destructive/30 bg-destructive/10 p-4 text-xs text-destructive">
          Unable to load provision details:{" "}
          {detailQuery.error instanceof Error ? detailQuery.error.message : "Unknown error"}
        </div>
      ) : detail ? (
        <div className="space-y-4">
          <div className="border-b border-border pb-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-sm bg-muted px-2 py-0.5 font-mono text-xs font-medium text-foreground">
                  {detail.id}
                </span>
                <span className="font-mono text-[11px] text-primary uppercase">
                  {detail.document_title}
                </span>
              </div>
              {onOpenDrawer && (
                <button
                  type="button"
                  onClick={() => onOpenDrawer(detail.id)}
                  className="inline-flex items-center gap-1 rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-muted-foreground hover:bg-muted hover:text-foreground"
                >
                  <Maximize2 className="h-3 w-3" />
                  Drawer
                </button>
              )}
            </div>

            <h2 className="mt-2 font-serif text-xl font-semibold text-foreground">
              {detail.provision_type.toUpperCase()} {detail.provision_number}
              {detail.heading ? ` — ${detail.heading}` : ""}
            </h2>

            <p className="mt-1 font-mono text-[11px] text-muted-foreground">
              Hierarchy: {detail.hierarchy_path}
            </p>
          </div>

          <div className="grid gap-3 rounded-sm border border-border bg-background p-3 text-xs sm:grid-cols-3">
            <div>
              <div className="font-mono text-[10px] text-muted-foreground uppercase">
                PDF Page Range
              </div>
              <div className="mt-0.5 font-mono font-medium text-foreground">
                {detail.page_start === detail.page_end
                  ? `Page ${detail.page_start}`
                  : `Pages ${detail.page_start}–${detail.page_end}`}
              </div>
            </div>

            <div>
              <div className="font-mono text-[10px] text-muted-foreground uppercase">
                Parser Status
              </div>
              <div className="mt-0.5 font-mono font-medium text-foreground">
                {detail.parse_status} ({detail.parse_confidence.toFixed(2)})
              </div>
            </div>

            <div>
              <div className="font-mono text-[10px] text-muted-foreground uppercase">
                Canonical Citation
              </div>
              <div className="mt-0.5 font-mono text-[11px] text-foreground">
                {detail.canonical_citation || "Unavailable"}
              </div>
            </div>
          </div>

          {(detail.warnings.length > 0 || detail.parse_status !== "parsed") && (
            <div className="rounded-sm border border-warning/35 bg-gold-soft p-3 text-xs text-warning">
              <div className="flex items-center gap-1.5 font-medium">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                Extraction / Parser Notice ({detail.parse_status})
              </div>
              {detail.warnings.length > 0 ? (
                <ul className="mt-1.5 list-disc space-y-1 pl-4">
                  {detail.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1">
                  This provision was flagged with parser status &ldquo;{detail.parse_status}&rdquo;.
                  Verify against the official PDF pages before relying on formatting boundaries.
                </p>
              )}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleCopyCitation()}
              className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground transition-colors hover:bg-muted"
            >
              {copied ? (
                <Check className="h-3.5 w-3.5 text-success" />
              ) : (
                <Copy className="h-3.5 w-3.5" />
              )}
              {copied ? "Citation copied" : "Copy citation"}
            </button>

            {onPinSection && (
              <button
                type="button"
                disabled={isPinBusy}
                onClick={() => onPinSection(detail)}
                className="inline-flex items-center gap-1.5 rounded-sm border border-primary/35 bg-accent px-3 py-1.5 font-mono text-xs text-accent-foreground transition-colors hover:bg-primary/15 disabled:opacity-50"
              >
                <Pin className="h-3.5 w-3.5" />
                {isPinned ? "Pinned to thread" : "Pin provision"}
              </button>
            )}

            <a
              href={detail.official_url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-primary transition-colors hover:bg-accent"
            >
              <ExternalLink className="h-3.5 w-3.5" />
              Official source
            </a>
          </div>

          <div>
            <div className="mb-2 flex items-center gap-1.5 font-mono text-[11px] tracking-wider text-muted-foreground uppercase">
              <FileText className="h-3.5 w-3.5" />
              Stored Statutory Text
            </div>
            <div className="max-h-[460px] overflow-y-auto rounded-sm border border-border bg-background p-4 font-serif text-[15px] leading-relaxed whitespace-pre-wrap text-foreground">
              {detail.full_text}
            </div>
          </div>
        </div>
      ) : null}
    </section>
  );
}
