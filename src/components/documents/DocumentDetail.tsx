import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { getDocumentSections, type DocumentResponse } from "@/lib/api";
import { ProvisionList } from "./ProvisionList";

interface DocumentDetailProps {
  document: DocumentResponse | null;
  onInspectSection: (sectionId: string) => void;
}

const PAGE_SIZE = 25;

export function DocumentDetail({ document, onInspectSection }: DocumentDetailProps) {
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    setOffset(0);
    setSearch("");
  }, [document?.id]);

  const sectionsQuery = useQuery({
    queryKey: ["document-sections", document?.id, search, offset],
    queryFn: ({ signal }) =>
      getDocumentSections(document!.id, { search, limit: PAGE_SIZE, offset }, signal),
    enabled: Boolean(document),
    retry: false,
  });

  if (!document) {
    return (
      <section className="rounded-sm border border-border bg-card p-6 text-center text-sm text-muted-foreground">
        Select one of the four primary legal instruments to inspect its parsed provisions.
      </section>
    );
  }

  return (
    <section className="rounded-sm border border-border bg-card p-5">
      <div className="border-b border-border pb-4">
        <div className="font-mono text-[11px] text-primary uppercase">{document.id}</div>
        <h2 className="mt-1 font-serif text-xl font-semibold text-foreground">{document.title}</h2>
        {document.source_version && (
          <p className="mt-1 text-xs text-muted-foreground">{document.source_version}</p>
        )}
        {document.warnings.length > 0 && (
          <div className="mt-3 rounded-sm border border-warning/30 bg-gold-soft p-2.5 text-xs text-warning">
            {document.warnings.join(" · ")}
          </div>
        )}
      </div>

      <div className="mt-4">
        <ProvisionList
          items={sectionsQuery.data?.items ?? []}
          total={sectionsQuery.data?.total ?? 0}
          search={search}
          onChangeSearch={(val) => {
            setSearch(val);
            setOffset(0);
          }}
          offset={offset}
          limit={PAGE_SIZE}
          onPageChange={setOffset}
          isLoading={sectionsQuery.isPending}
          onSelectSection={onInspectSection}
        />
      </div>
    </section>
  );
}
