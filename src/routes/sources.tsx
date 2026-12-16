import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { DocumentDetail } from "@/components/documents/DocumentDetail";
import { SourceDocumentList } from "@/components/documents/SourceDocumentList";
import { CitationDrawer } from "@/components/evidence/CitationDrawer";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import { ApiClientError, getDocuments } from "@/lib/api";

export const Route = createFileRoute("/sources")({
  head: () => ({
    meta: [{ title: "Sources — NIYAM Legal Research Workstation" }],
  }),
  component: SourcesPage,
});

function SourcesPage() {
  const [selectedDocId, setSelectedDocId] = useState<string | null>("IT_ACT_2000");
  const [inspectSectionId, setInspectSectionId] = useState<string | null>(null);

  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: ({ signal }) => getDocuments(signal),
    retry: false,
  });

  const isOffline =
    documentsQuery.isError &&
    (!(documentsQuery.error instanceof ApiClientError) || documentsQuery.error.isOffline);

  const documents = documentsQuery.data ?? [];
  const selectedDocument = documents.find((d) => d.id === selectedDocId) ?? documents[0] ?? null;

  return (
    <AppShell title="Sources" breadcrumb="Corpus">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Primary Statutory Instruments
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Registered Legal Sources
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Inspect the four primary Indian IT and Data Protection enactments, source checksums,
            extraction status, and parsed provisions.
          </p>
        </div>

        {isOffline ? (
          <ResearchError
            isOffline={true}
            message="Connect the Python FastAPI backend to load live source status, checksums, and parsed provisions."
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
          <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
            <div className="lg:col-span-5">
              <SourceDocumentList
                documents={documents}
                selectedDocumentId={selectedDocument?.id ?? null}
                onSelectDocument={setSelectedDocId}
              />
            </div>

            <div className="lg:col-span-7">
              <DocumentDetail document={selectedDocument} onInspectSection={setInspectSectionId} />
            </div>
          </div>
        )}
      </div>

      <CitationDrawer sectionId={inspectSectionId} onClose={() => setInspectSectionId(null)} />
    </AppShell>
  );
}
