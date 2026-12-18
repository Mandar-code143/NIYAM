import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";

import { SourceDocumentList } from "@/components/documents/SourceDocumentList";
import { getDocumentSections, type DocumentResponse, type SectionDetail } from "@/lib/api";
import { DocumentTree } from "./DocumentTree";
import { LibrarySearch } from "./LibrarySearch";
import { ProvisionDetailPanel } from "./ProvisionDetailPanel";
import { buildProvisionTree } from "./buildProvisionTree";

interface LibraryBrowserProps {
  documents: DocumentResponse[];
  initialDocumentId?: string | null | undefined;
  initialSectionId?: string | null | undefined;
  onOpenDrawer: (sectionId: string) => void;
  onPinSection?: ((detail: SectionDetail) => void) | undefined;
}

export function LibraryBrowser({
  documents,
  initialDocumentId,
  initialSectionId,
  onOpenDrawer,
  onPinSection,
}: LibraryBrowserProps) {
  const [selectedDocId, setSelectedDocId] = useState<string | null>(
    initialDocumentId || documents[0]?.id || "IT_ACT_2000",
  );
  const [selectedSectionId, setSelectedSectionId] = useState<string | null>(
    initialSectionId || null,
  );
  const [expandedByDoc, setExpandedByDoc] = useState<Record<string, Set<string>>>({});

  const selectedDocument = documents.find((d) => d.id === selectedDocId) ?? documents[0] ?? null;

  const sectionsQuery = useQuery({
    queryKey: ["library-document-sections", selectedDocument?.id],
    queryFn: ({ signal }) =>
      getDocumentSections(selectedDocument!.id, { limit: 500, offset: 0 }, signal),
    enabled: Boolean(selectedDocument),
    retry: false,
  });

  const treeResult = useMemo(() => {
    if (!selectedDocument) {
      return { nodes: [], provisionCount: 0, cyclicCount: 0, orphanParentCount: 0 };
    }
    return buildProvisionTree(selectedDocument, sectionsQuery.data?.items ?? []);
  }, [selectedDocument, sectionsQuery.data?.items]);

  // Expand the first branch automatically when a document tree first loads.
  useEffect(() => {
    if (!selectedDocument || treeResult.nodes.length === 0) return;
    setExpandedByDoc((prev) => {
      if (prev[selectedDocument.id]) {
        return prev;
      }
      const firstExpandable = treeResult.nodes.find((n) => n.children.length > 0);
      return {
        ...prev,
        [selectedDocument.id]: firstExpandable ? new Set([firstExpandable.id]) : new Set<string>(),
      };
    });
  }, [selectedDocument, treeResult.nodes]);

  const treeNodes = treeResult.nodes;

  // Auto-expand the branch containing a section picked from cross-document search.
  useEffect(() => {
    if (!selectedDocument || !selectedSectionId || treeNodes.length === 0) return;
    const pathToSection: string[] = [];
    const findPath = (nodes: typeof treeNodes): boolean => {
      for (const node of nodes) {
        if (node.kind === "provision" && node.provision?.id === selectedSectionId) {
          return true;
        }
        if (node.children.length > 0 && findPath(node.children)) {
          pathToSection.push(node.id);
          return true;
        }
      }
      return false;
    };
    if (findPath(treeNodes) && pathToSection.length > 0) {
      setExpandedByDoc((prev) => {
        const next = new Set(prev[selectedDocument.id] ?? []);
        let changed = false;
        for (const id of pathToSection) {
          if (!next.has(id)) {
            next.add(id);
            changed = true;
          }
        }
        return changed ? { ...prev, [selectedDocument.id]: next } : prev;
      });
    }
  }, [selectedDocument, selectedSectionId, treeNodes]);

  const currentExpanded = selectedDocument
    ? (expandedByDoc[selectedDocument.id] ?? new Set<string>())
    : new Set<string>();

  const handleToggleNode = (nodeId: string) => {
    if (!selectedDocument) return;
    setExpandedByDoc((prev) => {
      const next = new Set(prev[selectedDocument.id] ?? []);
      if (next.has(nodeId)) {
        next.delete(nodeId);
      } else {
        next.add(nodeId);
      }
      return { ...prev, [selectedDocument.id]: next };
    });
  };

  return (
    <div className="space-y-6">
      <LibrarySearch
        documents={documents}
        onSelectResult={(docId, sectionId) => {
          setSelectedDocId(docId);
          setSelectedSectionId(sectionId);
        }}
      />

      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        <div className="space-y-4 lg:col-span-5">
          <div>
            <div className="mb-2 font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
              Statutory Instruments ({documents.length})
            </div>
            <SourceDocumentList
              documents={documents}
              selectedDocumentId={selectedDocument?.id ?? null}
              onSelectDocument={(docId) => {
                setSelectedDocId(docId);
                setSelectedSectionId(null);
              }}
            />
          </div>

          {selectedDocument && (
            <section className="rounded-sm border border-border bg-card p-4">
              <div className="mb-3 border-b border-border pb-3">
                <div className="font-mono text-[10px] text-primary uppercase">
                  {selectedDocument.id}
                </div>
                <h2 className="mt-0.5 font-serif text-base font-semibold text-foreground">
                  {selectedDocument.title}
                </h2>
                {selectedDocument.warnings.length > 0 && (
                  <p className="mt-1.5 rounded-sm border border-warning/30 bg-gold-soft px-2.5 py-1.5 text-[11px] text-warning">
                    {selectedDocument.warnings.join(" · ")}
                  </p>
                )}
              </div>

              {sectionsQuery.isPending ? (
                <div className="py-8 text-center font-mono text-xs text-muted-foreground">
                  Loading statutory tree…
                </div>
              ) : sectionsQuery.isError ? (
                <div className="rounded-sm border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive">
                  Failed to load provisions for {selectedDocument.short_title}.
                </div>
              ) : (
                <DocumentTree
                  documentTitle={selectedDocument.title}
                  nodes={treeResult.nodes}
                  expandedIds={currentExpanded}
                  selectedSectionId={selectedSectionId}
                  onToggleNode={handleToggleNode}
                  onExpandAll={(ids) =>
                    setExpandedByDoc((prev) => ({
                      ...prev,
                      [selectedDocument.id]: new Set(ids),
                    }))
                  }
                  onCollapseAll={() =>
                    setExpandedByDoc((prev) => ({
                      ...prev,
                      [selectedDocument.id]: new Set<string>(),
                    }))
                  }
                  onSelectProvision={setSelectedSectionId}
                />
              )}
            </section>
          )}
        </div>

        <div className="lg:col-span-7 lg:sticky lg:top-20">
          <ProvisionDetailPanel
            sectionId={selectedSectionId}
            onOpenDrawer={onOpenDrawer}
            onPinSection={onPinSection}
          />
        </div>
      </div>
    </div>
  );
}
