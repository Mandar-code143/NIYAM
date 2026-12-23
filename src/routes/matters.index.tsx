import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { Briefcase, FolderPlus, MessageSquare, Printer } from "lucide-react";
import { useState, type FormEvent } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import {
  ApiClientError,
  createMatter,
  createThread,
  getMatterThreads,
  listMatters,
} from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/matters/")({
  validateSearch: (search: Record<string, unknown>) => ({
    matterId: typeof search["matterId"] === "string" ? search["matterId"] : undefined,
  }),
  head: () => ({
    meta: [{ title: "Matters — NIYAM Statutory Workstation" }],
  }),
  component: MattersPage,
});

function MattersPage() {
  const { matterId: initialMatterId } = Route.useSearch();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  const [selectedMatterId, setSelectedMatterId] = useState<string | null>(initialMatterId ?? null);
  const [name, setName] = useState("");
  const [referenceCode, setReferenceCode] = useState("");
  const [description, setDescription] = useState("");
  const [newThreadTitle, setNewThreadTitle] = useState("");

  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: ({ signal }) => listMatters(signal),
    retry: false,
  });

  const matters = mattersQuery.data ?? [];
  const activeMatterId = selectedMatterId ?? matters[0]?.id ?? null;
  const activeMatter = matters.find((m) => m.id === activeMatterId) ?? null;

  const threadsQuery = useQuery({
    queryKey: ["matter-threads", activeMatterId],
    queryFn: ({ signal }) => getMatterThreads(activeMatterId!, signal),
    enabled: Boolean(activeMatterId),
    retry: false,
  });

  const createMatterMutation = useMutation({
    mutationFn: () =>
      createMatter({
        name,
        reference_code: referenceCode || null,
        description: description || null,
      }),
    onSuccess: async (created) => {
      setName("");
      setReferenceCode("");
      setDescription("");
      setSelectedMatterId(created.id);
      await queryClient.invalidateQueries({ queryKey: ["matters"] });
    },
  });

  const createThreadMutation = useMutation({
    mutationFn: (title: string) => createThread(title, undefined, activeMatterId),
    onSuccess: async (created) => {
      setNewThreadTitle("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["matter-threads", activeMatterId] }),
        queryClient.invalidateQueries({ queryKey: ["threads"] }),
        queryClient.invalidateQueries({ queryKey: ["matters"] }),
      ]);
      void navigate({ to: "/threads", search: { threadId: created.id } });
    },
  });

  const isOffline =
    mattersQuery.isError &&
    (!(mattersQuery.error instanceof ApiClientError) || mattersQuery.error.isOffline);

  return (
    <AppShell title="Matters" breadcrumb="Workspaces">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Client &amp; Case Research Organization
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            Legal Research Matters
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Organize research threads, citations, and pinned provisions inside access-controlled
            matter workspaces and export matter research dossiers.
          </p>
        </div>

        {isOffline ? (
          <ResearchError
            isOffline={true}
            message="Connect the Python FastAPI service to create or open matter workspaces."
          />
        ) : (
          <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
            <div className="space-y-4 lg:col-span-5">
              <section className="rounded-sm border border-border bg-card p-5">
                <div className="flex items-center gap-2 border-b border-border pb-3">
                  <FolderPlus className="h-4 w-4 text-primary" />
                  <h2 className="font-serif text-lg font-medium text-foreground">
                    Create New Matter
                  </h2>
                </div>
                <form
                  onSubmit={(e: FormEvent) => {
                    e.preventDefault();
                    if (!name.trim()) return;
                    createMatterMutation.mutate();
                  }}
                  className="mt-3 space-y-2.5"
                >
                  <input
                    type="text"
                    required
                    placeholder="Matter name (e.g. Acme DPDP Compliance Audit)"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    className="h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs"
                  />
                  <input
                    type="text"
                    placeholder="Matter reference code (e.g. MAT-2026-041)"
                    value={referenceCode}
                    onChange={(e) => setReferenceCode(e.target.value)}
                    className="h-9 w-full rounded-sm border border-border-strong bg-background px-3 font-mono text-xs"
                  />
                  <textarea
                    rows={2}
                    placeholder="Scope / notes (optional)"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    className="w-full rounded-sm border border-border-strong bg-background p-2.5 text-xs"
                  />
                  {createMatterMutation.isError && (
                    <div className="text-xs text-destructive">
                      {createMatterMutation.error.message}
                    </div>
                  )}
                  <button
                    type="submit"
                    disabled={createMatterMutation.isPending}
                    className="inline-flex h-9 items-center gap-1.5 rounded-sm bg-primary px-4 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
                  >
                    <Briefcase className="h-3.5 w-3.5" />
                    <span>{createMatterMutation.isPending ? "Creating…" : "Create matter"}</span>
                  </button>
                </form>
              </section>

              <section className="rounded-sm border border-border bg-card p-4">
                <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                  Your Matters ({matters.length})
                </div>
                {matters.length === 0 ? (
                  <p className="mt-3 text-xs text-muted-foreground">
                    No matters created yet. Create a matter above to organize matter-specific
                    research.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {matters.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setSelectedMatterId(m.id)}
                        className={cn(
                          "w-full rounded-sm border px-3 py-2.5 text-left transition-colors",
                          m.id === activeMatterId
                            ? "border-primary bg-accent/60"
                            : "border-border bg-background hover:bg-muted/50",
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-medium text-xs text-foreground">{m.name}</span>
                          {m.reference_code && (
                            <span className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                              {m.reference_code}
                            </span>
                          )}
                        </div>
                        <div className="mt-1 font-mono text-[10px] text-muted-foreground">
                          {m.thread_count} thread{m.thread_count === 1 ? "" : "s"}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <div className="lg:col-span-7">
              {!activeMatter ? (
                <div className="rounded-sm border border-border bg-card p-8 text-center text-xs text-muted-foreground">
                  Select or create a matter to view its research threads and printable dossier.
                </div>
              ) : (
                <section className="space-y-4 rounded-sm border border-border bg-card p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                    <div>
                      <div className="flex items-center gap-2">
                        <h2 className="font-serif text-xl font-semibold text-foreground">
                          {activeMatter.name}
                        </h2>
                        {activeMatter.reference_code && (
                          <span className="rounded-sm border border-border bg-background px-2 py-0.5 font-mono text-[10px] text-primary">
                            {activeMatter.reference_code}
                          </span>
                        )}
                      </div>
                      {activeMatter.description && (
                        <p className="mt-1 text-xs text-muted-foreground">
                          {activeMatter.description}
                        </p>
                      )}
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Link
                        to="/matters/$matterId/print"
                        params={{ matterId: activeMatter.id }}
                        className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-foreground hover:bg-muted"
                      >
                        <Printer className="h-3.5 w-3.5" />
                        Print dossier
                      </Link>
                    </div>
                  </div>

                  <form
                    onSubmit={(e: FormEvent) => {
                      e.preventDefault();
                      if (!newThreadTitle.trim()) return;
                      createThreadMutation.mutate(newThreadTitle.trim());
                    }}
                    className="flex flex-wrap gap-2"
                  >
                    <input
                      type="text"
                      required
                      placeholder="New research thread inside this matter…"
                      value={newThreadTitle}
                      onChange={(e) => setNewThreadTitle(e.target.value)}
                      className="h-9 min-w-[240px] flex-1 rounded-sm border border-border-strong bg-background px-3 text-xs"
                    />
                    <button
                      type="submit"
                      disabled={createThreadMutation.isPending}
                      className="inline-flex h-9 items-center gap-1.5 rounded-sm bg-primary px-3 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
                    >
                      <MessageSquare className="h-3.5 w-3.5" />
                      <span>Start thread in matter</span>
                    </button>
                  </form>

                  <div className="space-y-2 pt-2">
                    <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                      Matter Research Threads ({threadsQuery.data?.total ?? 0})
                    </div>
                    {threadsQuery.isPending ? (
                      <p className="text-xs text-muted-foreground">Loading threads…</p>
                    ) : (threadsQuery.data?.items.length ?? 0) === 0 ? (
                      <p className="rounded-sm border border-dashed border-border p-4 text-xs text-muted-foreground">
                        No research threads attached to this matter yet.
                      </p>
                    ) : (
                      (threadsQuery.data?.items ?? []).map((t) => (
                        <Link
                          key={t.id}
                          to="/threads"
                          search={{ threadId: t.id }}
                          className="block rounded-sm border border-border bg-background px-3.5 py-2.5 transition-colors hover:border-primary/40 hover:bg-muted/40"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-xs text-foreground">{t.title}</span>
                            <span className="font-mono text-[10px] text-muted-foreground">
                              {t.answer_count} answers · {t.pin_count} pins
                            </span>
                          </div>
                          {t.latest_question && (
                            <p className="mt-1 truncate text-[11px] text-muted-foreground">
                              Latest: {t.latest_question}
                            </p>
                          )}
                        </Link>
                      ))
                    )}
                  </div>
                </section>
              )}
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
