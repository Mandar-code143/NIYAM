import { useQueries, useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, Printer, Scale } from "lucide-react";

import { ResearchError } from "@/components/research/ResearchError";
import {
  ApiClientError,
  getMatter,
  getMatterThreads,
  getThreadDetail,
  type CitationResponse,
} from "@/lib/api";

export const Route = createFileRoute("/matters/$matterId/print")({
  head: () => ({
    meta: [{ title: "Printable Matter Dossier — NIYAM" }],
  }),
  component: PrintableMatterPage,
});

function PrintableMatterPage() {
  const { matterId } = Route.useParams();

  const matterQuery = useQuery({
    queryKey: ["matter", matterId],
    queryFn: ({ signal }) => getMatter(matterId, signal),
    retry: false,
  });

  const threadsQuery = useQuery({
    queryKey: ["matter-threads", matterId],
    queryFn: ({ signal }) => getMatterThreads(matterId, signal),
    enabled: Boolean(matterQuery.data),
    retry: false,
  });

  const threadDetails = useQueries({
    queries: (threadsQuery.data?.items ?? []).map((t) => ({
      queryKey: ["thread-detail", t.id],
      queryFn: ({ signal }: { signal: AbortSignal }) => getThreadDetail(t.id, signal),
      retry: false,
    })),
  });

  const isOffline =
    matterQuery.isError &&
    (!(matterQuery.error instanceof ApiClientError) || matterQuery.error.isOffline);

  const uniqueRefs = new Map<string, CitationResponse>();
  for (const q of threadDetails) {
    if (!q.data) continue;
    for (const ans of q.data.answers) {
      for (const cit of ans.citations) {
        if (!uniqueRefs.has(cit.section_id)) uniqueRefs.set(cit.section_id, cit);
      }
    }
  }

  return (
    <div className="min-h-screen bg-background px-4 py-8 text-foreground print:bg-white print:p-0">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="no-print flex flex-wrap items-center justify-between gap-3 rounded-sm border border-border bg-card px-4 py-3 print:hidden">
          <Link
            to="/matters"
            search={{ matterId }}
            className="inline-flex items-center gap-1.5 font-mono text-xs text-primary hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to matters
          </Link>
          <button
            type="button"
            disabled={!matterQuery.data}
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-sm bg-primary px-4 py-1.5 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            <Printer className="h-3.5 w-3.5" />
            Print / Save as PDF
          </button>
        </div>

        {isOffline ? (
          <ResearchError isOffline={true} message="Connect backend to load matter dossier." />
        ) : matterQuery.isError ? (
          <ResearchError isOffline={false} message={matterQuery.error.message} />
        ) : matterQuery.data ? (
          <article className="space-y-6 rounded-sm border border-border bg-card p-6 print:border-none print:p-0">
            <header className="border-b border-border pb-4">
              <div className="flex items-center gap-2 font-mono text-[11px] text-primary uppercase">
                <Scale className="h-4 w-4" />
                <span>NIYAM Statutory Matter Dossier</span>
              </div>
              <h1 className="mt-2 font-serif text-3xl font-semibold text-foreground">
                {matterQuery.data.name}
              </h1>
              <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1 font-mono text-xs text-muted-foreground">
                {matterQuery.data.reference_code && (
                  <span>Ref: {matterQuery.data.reference_code}</span>
                )}
                <span>Matter ID: {matterQuery.data.id}</span>
                <span>Threads: {matterQuery.data.thread_count}</span>
              </div>
              {matterQuery.data.description && (
                <p className="mt-2 text-xs text-muted-foreground">{matterQuery.data.description}</p>
              )}
            </header>

            {threadDetails.map((q) => {
              const td = q.data;
              if (!td) return null;
              return (
                <section key={td.id} className="space-y-4 border-b border-border pb-5">
                  <h2 className="font-serif text-xl font-semibold text-foreground">
                    Thread: {td.title}
                  </h2>
                  {td.answers.map((ans, idx) => (
                    <div
                      key={ans.id}
                      className="break-inside-avoid rounded-sm border border-border bg-background p-4"
                    >
                      <div className="font-mono text-[10px] text-muted-foreground uppercase">
                        Query {idx + 1} · {ans.answerable ? "ANSWERABLE" : "REFUSED"}
                      </div>
                      <p className="mt-1 font-serif text-base font-medium text-foreground">
                        {ans.question}
                      </p>
                      <p className="mt-2 text-xs leading-relaxed whitespace-pre-wrap text-foreground">
                        {ans.answer}
                      </p>
                      {ans.citations.length > 0 && (
                        <div className="mt-2 flex flex-wrap gap-1.5 font-mono text-[10px] text-primary">
                          {ans.citations.map((c) => (
                            <span
                              key={c.section_id}
                              className="rounded-sm border border-primary/25 bg-accent px-1.5 py-0.5"
                            >
                              {c.canonical_citation || c.section_id}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                  {td.pins.length > 0 && (
                    <div className="space-y-1.5">
                      <div className="font-mono text-[10px] text-muted-foreground uppercase">
                        Pinned Items ({td.pins.length})
                      </div>
                      {td.pins.map((p) => (
                        <div
                          key={p.id}
                          className="rounded-sm border border-border bg-background px-3 py-2 text-xs"
                        >
                          <span className="font-medium">{p.title}</span>
                          {p.canonical_citation && (
                            <span className="ml-2 font-mono text-[10px] text-primary">
                              {p.canonical_citation}
                            </span>
                          )}
                          {p.note && <div className="mt-0.5 text-muted-foreground">{p.note}</div>}
                        </div>
                      ))}
                    </div>
                  )}
                </section>
              );
            })}

            {uniqueRefs.size > 0 && (
              <section className="space-y-2">
                <h2 className="font-serif text-lg font-semibold text-foreground">
                  Consolidated Verified Statutory References ({uniqueRefs.size})
                </h2>
                <ul className="space-y-1 font-mono text-xs text-muted-foreground">
                  {Array.from(uniqueRefs.values()).map((c) => (
                    <li key={c.section_id}>
                      {c.canonical_citation || c.section_id} — {c.official_url}
                    </li>
                  ))}
                </ul>
              </section>
            )}

            <footer className="border-t border-border pt-4 text-[11px] text-muted-foreground">
              NIYAM generates statutory legal research assistance only and does not constitute
              formal legal advice. Verify every citation against official Government of India
              publications.
            </footer>
          </article>
        ) : null}
      </div>
    </div>
  );
}
