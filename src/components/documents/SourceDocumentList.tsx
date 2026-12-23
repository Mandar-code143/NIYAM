import type { DocumentResponse } from "@/lib/api";
import { SourceDocumentRow } from "./SourceDocumentRow";

interface SourceDocumentListProps {
  documents: DocumentResponse[];
  selectedDocumentId: string | null;
  onSelectDocument: (documentId: string) => void;
}

export function SourceDocumentList({
  documents,
  selectedDocumentId,
  onSelectDocument,
}: SourceDocumentListProps) {
  return (
    <div className="space-y-3">
      {documents.map((doc) => (
        <SourceDocumentRow
          key={doc.id}
          document={doc}
          selected={doc.id === selectedDocumentId}
          onSelect={onSelectDocument}
        />
      ))}
    </div>
  );
}
