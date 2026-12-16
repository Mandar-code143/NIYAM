import { useMutation, useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";

import { CitationDrawer } from "@/components/evidence/CitationDrawer";
import { EvidencePanel } from "@/components/evidence/EvidencePanel";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchAnswer } from "@/components/research/ResearchAnswer";
import { ResearchComposer } from "@/components/research/ResearchComposer";
import { ResearchError } from "@/components/research/ResearchError";
import { ResearchLoading } from "@/components/research/ResearchLoading";
import {
  ApiClientError,
  askResearchQuestion,
  getDocuments,
  getHealth,
  type ResearchResponse,
} from "@/lib/api";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [{ title: "Research — NIYAM Legal Research Workstation" }],
  }),
  component: ResearchPage,
});

function ResearchPage() {
  const [question, setQuestion] = useState("");
  const [latestResult, setLatestResult] = useState<ResearchResponse | null>(null);
  const [drawerState, setDrawerState] = useState<{
    sectionId: string | null;
    verificationStatus: string | null;
  }>({ sectionId: null, verificationStatus: null });

  const healthQuery = useQuery({
    queryKey: ["backend-health"],
    queryFn: ({ signal }) => getHealth(signal),
    retry: false,
  });

  const documentsQuery = useQuery({
    queryKey: ["documents"],
    queryFn: ({ signal }) => getDocuments(signal),
    retry: false,
  });

  const askMutation = useMutation({
    mutationFn: (q: string) => askResearchQuestion(q),
    onSuccess: (data) => {
      setLatestResult(data);
    },
  });

  const isOffline =
    healthQuery.isError &&
    (!(healthQuery.error instanceof ApiClientError) || healthQuery.error.isOffline);

  const openCitationDrawer = (sectionId: string, verificationStatus?: string) => {
    setDrawerState({
      sectionId,
      verificationStatus: verificationStatus ?? null,
    });
  };

  return (
    <AppShell title="Research" breadcrumb="Workspace">
      <div className="space-y-6">
        <ResearchComposer
          question={question}
          onChangeQuestion={setQuestion}
          onSubmitQuestion={(q) => askMutation.mutate(q)}
          isSubmitting={askMutation.isPending}
          isOffline={isOffline}
        />

        {isOffline && (
          <ResearchError
            isOffline={true}
            message="The NIYAM Python FastAPI service is not reachable. Queries cannot be executed from the browser alone."
          />
        )}

        <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
          <div className="space-y-4 lg:col-span-7">
            {askMutation.isPending ? (
              <ResearchLoading />
            ) : askMutation.isError ? (
              <ResearchError
                isOffline={
                  askMutation.error instanceof ApiClientError && askMutation.error.isOffline
                }
                message={
                  askMutation.error instanceof Error
                    ? askMutation.error.message
                    : "Unable to complete research request."
                }
              />
            ) : latestResult ? (
              <ResearchAnswer result={latestResult} onSelectCitation={openCitationDrawer} />
            ) : (
              <section className="rounded-sm border border-border bg-card p-6">
                <div className="font-mono text-[11px] tracking-[0.14em] text-muted-foreground uppercase">
                  Day 1 Statutory Thin Slice
                </div>
                <h2 className="mt-2 font-serif text-xl font-medium text-foreground">
                  Evidence-grounded statutory answers
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  Every query retrieves matching provisions from the indexed Indian IT Act, 2000, IT
                  SPDI Rules, 2011, DPDP Act, 2023, and DPDP Rules, 2025, supplies those exact texts
                  to Gemini, and verifies every returned citation against the SQLite corpus before
                  displaying it.
                </p>
                <p className="mt-3 border-t border-border pt-3 text-xs text-muted-foreground">
                  Disclaimer: NIYAM is a statutory legal research aid, not personalized legal
                  advice. Verified source badges confirm provision identity in the stored corpus,
                  not independent legal validation.
                </p>
              </section>
            )}
          </div>

          <div className="lg:col-span-5">
            <EvidencePanel
              evidence={latestResult?.evidence ?? []}
              documents={documentsQuery.data ?? []}
              hasSearched={Boolean(latestResult)}
              onInspectSection={(secId) => {
                const cit = latestResult?.citations.find((c) => c.section_id === secId);
                openCitationDrawer(secId, cit?.verification_status);
              }}
            />
          </div>
        </div>
      </div>

      <CitationDrawer
        sectionId={drawerState.sectionId}
        verificationStatus={drawerState.verificationStatus}
        onClose={() => setDrawerState({ sectionId: null, verificationStatus: null })}
      />
    </AppShell>
  );
}
