import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { Briefcase, MessageSquare, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";

import { CitationDrawer } from "@/components/evidence/CitationDrawer";
import { EvidencePanel } from "@/components/evidence/EvidencePanel";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchAnswer } from "@/components/research/ResearchAnswer";
import { ResearchComposer } from "@/components/research/ResearchComposer";
import { ResearchError } from "@/components/research/ResearchError";
import { ResearchLoading } from "@/components/research/ResearchLoading";
import { PinToThreadDialog } from "@/components/threads/PinToThreadDialog";
import {
  ApiClientError,
  askResearchQuestion,
  createThread,
  getDocuments,
  getHealth,
  getThreadDetail,
  getThreads,
  listMatters,
  pinThreadItem,
  type ResearchResponse,
} from "@/lib/api";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [{ title: "Research — NIYAM Legal Research Workstation" }],
  }),
  component: ResearchPage,
});

function ResearchPage() {
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [selectedMatterId, setSelectedMatterId] = useState<string>("");
  const [selectedThreadId, setSelectedThreadId] = useState<string>("");
  const [creatingThread, setCreatingThread] = useState(false);
  const [newThreadTitle, setNewThreadTitle] = useState("");
  const [latestResult, setLatestResult] = useState<ResearchResponse | null>(null);
  const [pinNotice, setPinNotice] = useState<string | null>(null);
  const [pinDialogTarget, setPinDialogTarget] = useState<{
    sectionId: string;
    label: string;
    suggestionOnly: boolean;
  } | null>(null);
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

  const threadsQuery = useQuery({
    queryKey: ["threads", selectedMatterId],
    queryFn: ({ signal }) =>
      getThreads(
        selectedMatterId
          ? { limit: 30, offset: 0, matterId: selectedMatterId }
          : { limit: 30, offset: 0 },
        signal,
      ),
    retry: false,
  });

  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: ({ signal }) => listMatters(signal),
    retry: false,
  });

  const activeThreadDetailQuery = useQuery({
    queryKey: ["thread-detail", selectedThreadId],
    queryFn: ({ signal }) => getThreadDetail(selectedThreadId, signal),
    enabled: Boolean(selectedThreadId),
    retry: false,
  });

  const createThreadMutation = useMutation({
    mutationFn: (title: string) => createThread(title, undefined, selectedMatterId || null),
    onSuccess: async (created) => {
      setSelectedThreadId(created.id);
      setNewThreadTitle("");
      setCreatingThread(false);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["threads"] }),
        queryClient.invalidateQueries({ queryKey: ["matters"] }),
      ]);
    },
  });

  const askMutation = useMutation({
    mutationFn: (q: string) =>
      askResearchQuestion(q, selectedThreadId || null, undefined, selectedMatterId || null),
    onSuccess: async (data) => {
      setLatestResult(data);
      setPinNotice(null);
      if (data.thread_id) {
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: ["threads"] }),
          queryClient.invalidateQueries({ queryKey: ["thread-detail", data.thread_id] }),
        ]);
      }
    },
  });

  const pinMutation = useMutation({
    mutationFn: (payload: {
      threadId: string;
      target_type: "answer" | "section";
      answer_id?: string | null;
      section_id?: string | null;
      suggestion_only?: boolean;
    }) =>
      pinThreadItem(payload.threadId, {
        target_type: payload.target_type,
        answer_id: payload.answer_id ?? null,
        section_id: payload.section_id ?? null,
        suggestion_only: Boolean(payload.suggestion_only),
      }),
    onSuccess: async (pin) => {
      setPinNotice(`Pinned ${pin.target_type === "answer" ? "answer" : pin.title} to thread.`);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["threads"] }),
        queryClient.invalidateQueries({ queryKey: ["thread-detail", pin.thread_id] }),
      ]);
    },
    onError: (err) => {
      setPinNotice(err instanceof Error ? err.message : "Could not save pin.");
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

  const activePins = activeThreadDetailQuery.data?.pins ?? [];
  const pinnedAnswerIds = new Set(
    activePins.filter((p) => p.target_type === "answer" && p.answer_id).map((p) => p.answer_id!),
  );
  const pinnedSectionIds = new Set(
    activePins.filter((p) => p.target_type === "section" && p.section_id).map((p) => p.section_id!),
  );

  const handleCreateThreadSubmit = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = newThreadTitle.trim();
    if (!cleaned || createThreadMutation.isPending) return;
    createThreadMutation.mutate(cleaned);
  };

  return (
    <AppShell title="Research" breadcrumb="Workspace">
      <div className="space-y-6">
        <section className="rounded-sm border border-border bg-card px-4 py-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-1.5">
                <Briefcase className="h-4 w-4 text-primary" />
                <label
                  htmlFor="active-matter-selector"
                  className="font-mono text-[11px] tracking-wider text-muted-foreground uppercase"
                >
                  Matter:
                </label>
                <select
                  id="active-matter-selector"
                  value={selectedMatterId}
                  onChange={(e) => {
                    setSelectedMatterId(e.target.value);
                    setSelectedThreadId("");
                  }}
                  disabled={isOffline}
                  className="h-8 rounded-sm border border-border-strong bg-background px-2 text-xs text-foreground focus:border-primary focus:outline-none"
                >
                  <option value="">All / No matter</option>
                  {(mattersQuery.data ?? []).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.reference_code ? `[${m.reference_code}] ` : ""}
                      {m.name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="flex items-center gap-2">
                <MessageSquare className="h-4 w-4 text-primary" />
                <label
                  htmlFor="active-thread-selector"
                  className="font-mono text-[11px] tracking-wider text-muted-foreground uppercase"
                >
                  Active Thread:
                </label>
                <select
                  id="active-thread-selector"
                  value={selectedThreadId}
                  onChange={(e) => setSelectedThreadId(e.target.value)}
                  disabled={isOffline}
                  className="h-8 rounded-sm border border-border-strong bg-background px-2.5 text-xs text-foreground focus:border-primary focus:outline-none"
                >
                  <option value="">Quick single query (unassigned)</option>
                  {(threadsQuery.data?.items ?? []).map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.title} ({t.answer_count} queries)
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                disabled={isOffline}
                onClick={() => setCreatingThread((v) => !v)}
                className="inline-flex items-center gap-1 rounded-sm border border-border bg-background px-2.5 py-1 font-mono text-[11px] text-foreground hover:bg-muted disabled:opacity-50"
              >
                <Plus className="h-3 w-3" />
                New thread
              </button>

              {selectedThreadId && (
                <Link
                  to="/threads"
                  search={{ threadId: selectedThreadId }}
                  className="rounded-sm border border-primary/30 bg-accent px-2.5 py-1 font-mono text-[11px] text-accent-foreground hover:bg-primary/15"
                >
                  Open thread &amp; pins
                </Link>
              )}
            </div>
          </div>

          {creatingThread && (
            <form
              onSubmit={handleCreateThreadSubmit}
              className="mt-3 flex flex-wrap gap-2 border-t border-border pt-3"
            >
              <input
                type="text"
                value={newThreadTitle}
                maxLength={200}
                onChange={(e) => setNewThreadTitle(e.target.value)}
                placeholder="Enter a title for the saved research thread..."
                className="h-8 min-w-[240px] flex-1 rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
              />
              <button
                type="submit"
                disabled={!newThreadTitle.trim() || createThreadMutation.isPending}
                className="rounded-sm bg-primary px-3 py-1 font-mono text-[11px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              >
                Create &amp; attach
              </button>
            </form>
          )}
        </section>

        <ResearchComposer
          question={question}
          onChangeQuestion={setQuestion}
          onSubmitQuestion={(q) => askMutation.mutate(q)}
          isSubmitting={askMutation.isPending}
          isOffline={isOffline}
        />

        {pinNotice && (
          <div className="rounded-sm border border-primary/30 bg-accent px-4 py-2.5 font-mono text-xs text-accent-foreground">
            {pinNotice}
          </div>
        )}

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
              <ResearchAnswer
                result={latestResult}
                onSelectCitation={openCitationDrawer}
                onPinAnswer={
                  latestResult.thread_id
                    ? (ansId) =>
                        pinMutation.mutate({
                          threadId: latestResult.thread_id!,
                          target_type: "answer",
                          answer_id: ansId,
                        })
                    : undefined
                }
                isAnswerPinned={pinnedAnswerIds.has(latestResult.answer_id)}
                onPinSection={(secId, suggestionOnly = false) => {
                  const destThreadId = latestResult.thread_id || selectedThreadId;
                  if (destThreadId) {
                    pinMutation.mutate({
                      threadId: destThreadId,
                      target_type: "section",
                      section_id: secId,
                      suggestion_only: suggestionOnly,
                    });
                  } else {
                    setPinDialogTarget({
                      sectionId: secId,
                      label: secId,
                      suggestionOnly,
                    });
                  }
                }}
                pinnedSectionIds={pinnedSectionIds}
                isPinBusy={pinMutation.isPending}
              />
            ) : (
              <section className="rounded-sm border border-border bg-card p-6">
                <div className="font-mono text-[11px] tracking-[0.14em] text-muted-foreground uppercase">
                  NIYAM Statutory Workstation
                </div>
                <h2 className="mt-2 font-serif text-xl font-medium text-foreground">
                  Evidence-grounded statutory answers
                </h2>
                <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                  Every query retrieves matching provisions from the indexed Indian IT Act, 2000, IT
                  SPDI Rules, 2011, DPDP Act, 2023, and DPDP Rules, 2025 via hybrid search (Exact
                  Identifier + FTS5 + ChromaDB Semantic RRF), supplies those exact texts to Gemini,
                  and verifies every returned citation against the SQLite corpus before displaying
                  it.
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
      <PinToThreadDialog
        open={Boolean(pinDialogTarget)}
        targetLabel={pinDialogTarget?.label ?? ""}
        sectionId={pinDialogTarget?.sectionId ?? null}
        suggestionOnly={Boolean(pinDialogTarget?.suggestionOnly)}
        onClose={() => setPinDialogTarget(null)}
        onPinned={(tid) => {
          setSelectedThreadId(tid);
          setPinNotice(`Pinned provision to research thread ${tid.slice(0, 8)}.`);
        }}
      />
    </AppShell>
  );
}
