import { BookMarked, Scale } from "lucide-react";

import type { DocumentResponse, EvidenceResponse } from "@/lib/api";
import { EvidenceItem } from "./EvidenceItem";

interface EvidencePanelProps {
  evidence: EvidenceResponse[];
  documents?: DocumentResponse[];
  hasSearched: boolean;
  onInspectSection: (sectionId: string) => void;
}

export function EvidencePanel({
  evidence,
  documents = [],
  hasSearched,
  onInspectSection,
}: EvidencePanelProps) {
  const titleById = new Map(documents.map((d) => [d.id, d.short_title || d.title]));

  return (
    <section
      aria-label="Statutory evidence"
      className="rounded-sm border border-border bg-card p-5"
    >
      <div className="flex items-center justify-between border-b border-border pb-3">
        <div className="flex items-center gap-2">
          <BookMarked className="h-4 w-4 text-primary" strokeWidth={1.75} />
          <h2 className="font-serif text-lg font-medium text-foreground">Statutory Evidence</h2>
        </div>
        <span className="font-mono text-xs text-muted-foreground">
          {hasSearched ? `${evidence.length} retrieved` : "Awaiting query"}
        </span>
      </div>

      {!hasSearched ? (
        <div className="py-10 text-center">
          <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-sm border border-border bg-background text-muted-foreground">
            <Scale className="h-5 w-5" strokeWidth={1.5} />
          </div>
          <p className="mt-3 text-sm font-medium text-foreground">
            Statutory evidence appears here after retrieval
          </p>
          <p className="mx-auto mt-1 max-w-xs text-xs leading-relaxed text-muted-foreground">
            Submit a question to retrieve matching provisions from the indexed Indian IT and Data
            Protection Acts and Rules.
          </p>
        </div>
      ) : evidence.length === 0 ? (
        <div className="py-10 text-center">
          <p className="text-sm font-medium text-foreground">No supporting passages retrieved</p>
          <p className="mx-auto mt-1 max-w-xs text-xs leading-relaxed text-muted-foreground">
            No statutory provisions in the indexed corpus matched this query. Check the Sources or
            Ingestion pages if the corpus has not been ingested yet.
          </p>
        </div>
      ) : (
        <div className="mt-4 space-y-3">
          {evidence.map((item, idx) => (
            <EvidenceItem
              key={item.chunk_id || `${item.section_id}-${idx}`}
              item={item}
              documentTitle={titleById.get(item.document_id) ?? item.document_id}
              onInspect={onInspectSection}
            />
          ))}
        </div>
      )}
    </section>
  );
}
