import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { CitationDrawer } from "@/components/evidence/CitationDrawer";
import { AppShell } from "@/components/layout/AppShell";
import { LibraryBrowser } from "@/components/library/LibraryBrowser";
import { ResearchError } from "@/components/research/ResearchError";
import { PinToThreadDialog } from "@/components/threads/PinToThreadDialog";
import { ApiClientError, getDocuments, type SectionDetail } from "@/lib/api";

export const Route = createFileRoute("/sources")({
  validateSearch: (search: Record<string, unknown>) => ({
    documentId: typeof search["documentId"] === "string" ? search["documentId"] : undefined,
    sectionId: typeof search["sectionId"] === "string" ? search["sectionId"] : undefined,
  }),
  head: () => ({
    meta: [{ title: "Statutory Library — NIYAM Legal Research Workstation" }],
  }),
  component: SourcesPage,
});

function SourcesPage() {
  const { documentId, sectionId } = Route.useSearch();
  const [inspectSectionId, setInspectSectionId] = useState<string | null>(null);
  const [pinTarget, setPinTarget] = useState<{ sectionId: string; label: string } | null>(null);
  const [pinToast, setPinToast] = useState<string | null>(null);

  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: ({ signal }) => getDocuments(signal),
    retry: false,
  });

  const isOffline =
    documentsQuery.isError &&
    (!(documentsQuery.error instanceof ApiClientError) || documentsQuery.error.isOffline);

  const documents = documentsQuery.data ?? [];

  return (
    <AppShell title="Statutory Library" breadcrumb="Corpus">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Primary Statutory Instruments
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Statutory Library Browser
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Browse chapters, sections, rules, and schedules across all four Indian IT and Data
            Protection instruments, search provisions, and inspect authoritative statutory text.
          </p>
        </div>

        {isOffline ? (
          <ResearchError
            isOffline={true}
            message="Connect the Python FastAPI backend to browse the hierarchical statutory library and search provisions."
          />
        ) : documentsQuery.isPending ? (
          <div className="rounded-sm border border-border bg-card p-8 text-center text-sm text-muted-foreground">
            Loading registered statutory documents…
          </div>
        ) : documentsQuery.isError ? (
          <ResearchError
            isOffline={false}
            message={
              documentsQuery.error instanceof Error
                ? documentsQuery.error.message
                : "Failed to load sources."
            }
          />
        ) : (
          <LibraryBrowser
            documents={documents}
            initialDocumentId={documentId}
            initialSectionId={sectionId}
            onOpenDrawer={setInspectSectionId}
            onPinSection={(detail: SectionDetail) =>
              setPinTarget({
                sectionId: detail.id,
                label:
                  detail.canonical_citation ||
                  `${detail.provision_type.toUpperCase()} ${detail.provision_number}`,
              })
            }
          />
        )}

        {pinToast && (
          <div className="rounded-sm border border-primary/35 bg-accent px-4 py-2.5 font-mono text-xs text-accent-foreground">
            {pinToast}
          </div>
        )}
      </div>

      <CitationDrawer sectionId={inspectSectionId} onClose={() => setInspectSectionId(null)} />
      <PinToThreadDialog
        open={Boolean(pinTarget)}
        targetLabel={pinTarget?.label ?? ""}
        sectionId={pinTarget?.sectionId ?? null}
        onClose={() => setPinTarget(null)}
        onPinned={(tid) => setPinToast(`Pinned provision to research thread ${tid.slice(0, 8)}.`)}
      />
    </AppShell>
  );
}
