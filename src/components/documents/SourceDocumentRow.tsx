import { ChevronRight, ExternalLink } from "lucide-react";

import type { DocumentResponse } from "@/lib/api";
import { cn } from "@/lib/utils";
import { SourceStatus } from "./SourceStatus";

interface SourceDocumentRowProps {
  document: DocumentResponse;
  selected: boolean;
  onSelect: (documentId: string) => void;
}

export function SourceDocumentRow({ document, selected, onSelect }: SourceDocumentRowProps) {
  const downloadState = document.source_file_path ? "downloaded" : "missing";

  return (
    <div
      className={cn(
        "rounded-sm border bg-card p-4 transition-colors",
        selected ? "border-primary bg-accent/40" : "border-border hover:border-border-strong",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-sm bg-muted px-2 py-0.5 font-mono text-[11px] font-medium text-foreground">
              {document.id}
            </span>
            <span className="font-mono text-[11px] text-muted-foreground uppercase">
              {document.document_type} · {document.year}
            </span>
          </div>

          <h3 className="mt-2 font-serif text-lg font-medium text-foreground">{document.title}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">{document.issuing_authority}</p>
        </div>

        <button
          type="button"
          onClick={() => onSelect(document.id)}
          className={cn(
            "inline-flex shrink-0 items-center gap-1 rounded-sm border px-3 py-1.5 font-mono text-xs transition-colors",
            selected
              ? "border-primary bg-primary text-primary-foreground"
              : "border-border bg-background text-foreground hover:bg-muted",
          )}
        >
          <span>{selected ? "Selected" : "Inspect provisions"}</span>
          <ChevronRight className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <SourceStatus status={downloadState} labelPrefix="PDF" />
        <SourceStatus status={document.extraction_status} labelPrefix="Extract" />
        <SourceStatus status={document.ingestion_status} labelPrefix="Parse" />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3 border-t border-border pt-3 text-xs sm:grid-cols-4">
        <div>
          <span className="font-mono text-[10px] text-muted-foreground uppercase">Provisions</span>
          <div className="mt-0.5 font-mono font-medium text-foreground">
            {document.provision_count}
          </div>
        </div>
        <div>
          <span className="font-mono text-[10px] text-muted-foreground uppercase">Pages</span>
          <div className="mt-0.5 font-mono font-medium text-foreground">
            {document.extracted_page_count} / {document.page_count ?? "—"}
          </div>
        </div>
        <div className="col-span-2">
          <span className="font-mono text-[10px] text-muted-foreground uppercase">SHA-256</span>
          <div className="mt-0.5 truncate font-mono text-[11px] text-muted-foreground">
            {document.source_sha256 ?? "Not computed"}
          </div>
        </div>
      </div>

      <div className="mt-2.5 flex items-center justify-between gap-2 text-xs">
        <a
          href={document.official_url}
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 font-mono text-[11px] text-primary hover:underline"
        >
          <ExternalLink className="h-3 w-3" />
          Official source record
        </a>
        {document.warnings.length > 0 && (
          <span className="font-mono text-[11px] text-warning">
            {document.warnings.length} notice{document.warnings.length === 1 ? "" : "s"}
          </span>
        )}
      </div>
    </div>
  );
}
