import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { useEffect, useState } from "react";

import { CitationDrawer } from "@/components/evidence/CitationDrawer";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import { ThreadList } from "@/components/threads/ThreadList";
import { ThreadWorkspace } from "@/components/threads/ThreadWorkspace";
import { ApiClientError, createThread, getThreadDetail, getThreads } from "@/lib/api";

export const Route = createFileRoute("/threads/")({
  validateSearch: (search: Record<string, unknown>) => ({
    threadId: typeof search["threadId"] === "string" ? search["threadId"] : undefined,
  }),
  head: () => ({
    meta: [{ title: "Research Threads — NIYAM Legal Research Workstation" }],
  }),
  component: ThreadsPage,
});

function ThreadsPage() {
  const { threadId: initialThreadId } = Route.useSearch();
  const queryClient = useQueryClient();
  const [selectedThreadId, setSelectedThreadId] = useState<string | null>(initialThreadId ?? null);
  const [drawerState, setDrawerState] = useState<{
    sectionId: string | null;
    verificationStatus: string | null;
  }>({ sectionId: null, verificationStatus: null });

  const threadsQuery = useQuery({
    queryKey: ["threads"],
    queryFn: ({ signal }) => getThreads({ limit: 50, offset: 0 }, signal),
    retry: false,
  });

  useEffect(() => {
    if (initialThreadId) {
      setSelectedThreadId(initialThreadId);
    }
  }, [initialThreadId]);

  const threads = threadsQuery.data?.items ?? [];
  const activeThreadId = selectedThreadId ?? threads[0]?.id ?? null;

  const detailQuery = useQuery({
    queryKey: ["thread-detail", activeThreadId],
    queryFn: ({ signal }) => getThreadDetail(activeThreadId!, signal),
    enabled: Boolean(activeThreadId),
    retry: false,
  });

  const createMutation = useMutation({
    mutationFn: (title: string) => createThread(title),
    onSuccess: async (created) => {
      setSelectedThreadId(created.id);
      await queryClient.invalidateQueries({ queryKey: ["threads"] });
    },
  });

  const isOffline =
    threadsQuery.isError &&
    (!(threadsQuery.error instanceof ApiClientError) || threadsQuery.error.isOffline);

  return (
    <AppShell title="Research Threads" breadcrumb="Workspace">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Persistent Legal Research Sessions
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Saved Threads &amp; Pinned Authorities
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Revisit multi-turn research conversations, preserve verified statutory references and
            pinned provisions in SQLite, and export clean printable research notes.
          </p>
        </div>

        {isOffline ? (
          <ResearchError
            isOffline={true}
            message="Connect the Python FastAPI service to create, browse, or resume persistent research threads."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
            <div className="lg:col-span-4">
              <ThreadList
                threads={threads}
                activeThreadId={activeThreadId}
                isLoading={threadsQuery.isPending}
                isCreating={createMutation.isPending}
                onSelectThread={setSelectedThreadId}
                onCreateThread={async (title) => {
                  await createMutation.mutateAsync(title);
                }}
              />
            </div>

            <div className="lg:col-span-8">
              {!activeThreadId ? (
                <section className="rounded-sm border border-border bg-card p-8 text-center">
                  <h2 className="font-serif text-xl font-medium text-foreground">
                    Select or create a research thread
                  </h2>
                  <p className="mx-auto mt-2 max-w-md text-xs leading-relaxed text-muted-foreground">
                    Use &ldquo;New thread&rdquo; on the left to begin a persistent research session
                    whose queries, answers, verified citations, and pinned provisions remain stored
                    in SQLite.
                  </p>
                </section>
              ) : detailQuery.isPending ? (
                <div className="rounded-sm border border-border bg-card p-8 text-center font-mono text-xs text-muted-foreground">
                  Loading research thread…
                </div>
              ) : detailQuery.isError ? (
                <ResearchError
                  isOffline={
                    detailQuery.error instanceof ApiClientError && detailQuery.error.isOffline
                  }
                  message={
                    detailQuery.error instanceof Error
                      ? detailQuery.error.message
                      : "Could not load selected thread."
                  }
                />
              ) : detailQuery.data ? (
                <ThreadWorkspace
                  thread={detailQuery.data}
                  isOffline={isOffline}
                  onSelectCitation={(secId, verificationStatus) =>
                    setDrawerState({
                      sectionId: secId,
                      verificationStatus: verificationStatus ?? null,
                    })
                  }
                />
              ) : null}
            </div>
          </div>
        )}
      </div>

      <CitationDrawer
        sectionId={drawerState.sectionId}
        verificationStatus={drawerState.verificationStatus}
        onClose={() => setDrawerState({ sectionId: null, verificationStatus: null })}
      />
    </AppShell>
  );
}
