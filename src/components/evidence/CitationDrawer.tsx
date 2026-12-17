import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  FileText,
  Loader2,
} from "lucide-react";
import { useState } from "react";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { getSectionDetail } from "@/lib/api";

interface CitationDrawerProps {
  sectionId: string | null;
  verificationStatus?: string | null;
  onClose: () => void;
}

export function CitationDrawer({ sectionId, verificationStatus, onClose }: CitationDrawerProps) {
  const [copied, setCopied] = useState(false);

  const detailQuery = useQuery({
    queryKey: ["section-detail", sectionId],
    queryFn: ({ signal }) => getSectionDetail(sectionId!, signal),
    enabled: Boolean(sectionId),
    retry: false,
  });

  const detail = detailQuery.data;

  const handleCopyReference = async () => {
    if (!detail) return;
    const pageStr =
      detail.page_start === detail.page_end
        ? `p. ${detail.page_start}`
        : `pp. ${detail.page_start}-${detail.page_end}`;
    const refText = `${detail.document_title}, ${detail.provision_type} ${detail.provision_number}${
      detail.heading ? ` (${detail.heading})` : ""
    } [${detail.id}, ${pageStr}] — ${detail.official_url}`;
    await navigator.clipboard.writeText(refText);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 2000);
  };

  return (
    <Sheet open={Boolean(sectionId)} onOpenChange={(open) => !open && onClose()}>
      <SheetContent
        side="right"
        className="w-full overflow-y-auto border-l border-border bg-card p-6 sm:max-w-xl"
      >
        <SheetHeader className="border-b border-border pb-4 text-left">
          <div className="flex flex-wrap items-center gap-2 pr-6">
            <span className="rounded-sm bg-muted px-2 py-0.5 font-mono text-xs text-foreground">
              {sectionId}
            </span>
            {verificationStatus === "verified_source_reference" ? (
              <span className="inline-flex items-center gap-1 rounded-sm border border-primary/30 bg-accent px-2 py-0.5 font-mono text-[11px] text-success">
                <CheckCircle2 className="h-3 w-3" />
                Source reference verified
              </span>
            ) : verificationStatus ? (
              <span className="inline-flex items-center gap-1 rounded-sm border border-warning/30 bg-gold-soft px-2 py-0.5 font-mono text-[11px] text-warning">
                <AlertTriangle className="h-3 w-3" />
                {verificationStatus}
              </span>
            ) : null}
          </div>

          <SheetTitle className="mt-2 font-serif text-xl font-semibold text-foreground">
            {detail
              ? `${detail.provision_type.toUpperCase()} ${detail.provision_number}${
                  detail.heading ? ` — ${detail.heading}` : ""
                }`
              : "Loading statutory provision…"}
          </SheetTitle>
          <SheetDescription className="text-xs text-muted-foreground">
            {detail
              ? `${detail.canonical_citation ? `${detail.canonical_citation} · ` : ""}${detail.document_title} · ${detail.hierarchy_path}`
              : "Retrieving exact stored provision text from the NIYAM database."}
          </SheetDescription>
        </SheetHeader>

        {detailQuery.isPending ? (
          <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>Loading full statutory text…</span>
          </div>
        ) : detailQuery.isError ? (
          <div className="mt-6 rounded-sm border border-destructive/30 bg-destructive/10 p-4 text-sm text-destructive">
            Could not load full provision details:{" "}
            {detailQuery.error instanceof Error ? detailQuery.error.message : "Unknown error"}
          </div>
        ) : detail ? (
          <div className="mt-5 space-y-5">
            <div className="grid grid-cols-2 gap-3 rounded-sm border border-border bg-background p-3 text-xs">
              <div>
                <div className="font-mono text-[10px] text-muted-foreground uppercase">
                  Original Page Range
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
                  {detail.parse_status} (heuristic {detail.parse_confidence.toFixed(2)})
                </div>
              </div>
              {detail.source_version && (
                <div className="col-span-2">
                  <div className="font-mono text-[10px] text-muted-foreground uppercase">
                    Source Version
                  </div>
                  <div className="mt-0.5 text-foreground">{detail.source_version}</div>
                </div>
              )}
            </div>

            {detail.warnings.length > 0 && (
              <div className="rounded-sm border border-warning/30 bg-gold-soft p-3 text-xs text-warning">
                <div className="flex items-center gap-1.5 font-medium">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  Parser Warnings
                </div>
                <ul className="mt-1.5 list-disc space-y-1 pl-4">
                  {detail.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => void handleCopyReference()}
                className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground transition-colors hover:bg-muted"
              >
                {copied ? (
                  <Check className="h-3.5 w-3.5 text-success" />
                ) : (
                  <Copy className="h-3.5 w-3.5" />
                )}
                {copied ? "Reference copied" : "Copy citation reference"}
              </button>

              <a
                href={detail.official_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-primary transition-colors hover:bg-accent"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                Official source URL
              </a>
            </div>

            <div>
              <div className="mb-2 flex items-center gap-1.5 font-mono text-[11px] tracking-wider text-muted-foreground uppercase">
                <FileText className="h-3.5 w-3.5" />
                Stored Statutory Text
              </div>
              <div className="rounded-sm border border-border bg-background p-4 font-serif text-[15px] leading-relaxed whitespace-pre-wrap text-foreground">
                {detail.full_text}
              </div>
            </div>
          </div>
        ) : null}
      </SheetContent>
    </Sheet>
  );
}
