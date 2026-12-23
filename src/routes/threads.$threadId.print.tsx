import { useQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowLeft, Printer, Scale } from "lucide-react";

import { ResearchError } from "@/components/research/ResearchError";
import { ApiClientError, getThreadDetail, type CitationResponse } from "@/lib/api";

export const Route = createFileRoute("/threads/$threadId/print")({
  head: () => ({
    meta: [{ title: "Printable Research Note — NIYAM" }],
  }),
  component: PrintableThreadNotePage,
});

function PrintableThreadNotePage() {
  const { threadId } = Route.useParams();

  const detailQuery = useQuery({
    queryKey: ["thread-detail", threadId],
    queryFn: ({ signal }) => getThreadDetail(threadId, signal),
    retry: false,
  });

  const isOffline =
    detailQuery.isError &&
    (!(detailQuery.error instanceof ApiClientError) || detailQuery.error.isOffline);

  const thread = detailQuery.data;

  // Deduplicate all verified citations across the thread for the consolidated statutory references section.
  const uniqueReferences = new Map<string, CitationResponse>();
  if (thread) {
    for (const turn of thread.answers) {
      for (const cit of turn.citations) {
        if (!uniqueReferences.has(cit.section_id)) {
          uniqueReferences.set(cit.section_id, cit);
        }
      }
    }
  }
  const referenceList = Array.from(uniqueReferences.values());

  return (
    <div className="min-h-screen bg-background px-4 py-8 text-foreground print:bg-white print:p-0">
      <div className="mx-auto max-w-4xl space-y-6">
        <div className="no-print flex flex-wrap items-center justify-between gap-3 rounded-sm border border-border bg-card px-4 py-3 print:hidden">
          <Link
            to="/threads"
            search={{ threadId }}
            className="inline-flex items-center gap-1.5 font-mono text-xs text-primary hover:underline"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to thread
          </Link>

          <button
            type="button"
            disabled={!thread}
            onClick={() => window.print()}
            className="inline-flex items-center gap-1.5 rounded-sm bg-primary px-4 py-1.5 font-mono text-xs font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:opacity-50"
          >
            <Printer className="h-3.5 w-3.5" />
            Print / Save as PDF
          </button>
        </div>

        {detailQuery.isPending ? (
          <div className="rounded-sm border border-border bg-card p-10 text-center font-mono text-xs text-muted-foreground">
            Preparing printable statutory research note…
          </div>
        ) : detailQuery.isError ? (
          <ResearchError
            isOffline={isOffline}
            message={
              detailQuery.error instanceof Error
                ? detailQuery.error.message
                : "Unable to load thread for printing."
            }
          />
        ) : thread ? (
          <article className="space-y-8 rounded-sm border border-border bg-card p-8 print:border-0 print:bg-white print:p-0">
            {/* Document Header */}
            <header className="border-b border-border pb-6">
              <div className="flex items-center gap-2 font-mono text-[11px] tracking-[0.16em] text-primary uppercase">
                <Scale className="h-3.5 w-3.5" />
                NIYAM Statutory Legal Research Note
              </div>
              <h1 className="mt-2 font-serif text-3xl font-semibold text-foreground">
                {thread.title}
              </h1>
              <div className="mt-3 grid gap-2 text-xs text-muted-foreground sm:grid-cols-2">
                <div>
                  <span className="font-mono uppercase">Generated: </span>
                  {new Date().toLocaleString()}
                </div>
                <div>
                  <span className="font-mono uppercase">Thread ID: </span>
                  <span className="font-mono">{thread.id}</span>
                </div>
                <div className="sm:col-span-2">
                  <span className="font-mono uppercase">Corpus Scope: </span>
                  Information Technology Act, 2000; IT (SPDI) Rules, 2011; Digital Personal Data
                  Protection Act, 2023; Digital Personal Data Protection Rules, 2025.
                </div>
              </div>
            </header>

            {/* Research Conversation */}
            <section className="space-y-5">
              <h2 className="border-b border-border pb-2 font-serif text-xl font-semibold text-foreground">
                1. Research Queries &amp; Recorded Responses ({thread.answers.length})
              </h2>

              {thread.answers.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No research queries have been recorded in this thread yet.
                </p>
              ) : (
                <div className="space-y-5">
                  {thread.answers.map((turn, idx) => (
                    <div
                      key={turn.id}
                      className="print-card space-y-3 rounded-sm border border-border bg-background p-5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2 font-mono text-[11px]">
                        <span className="font-semibold text-foreground">
                          Query {idx + 1} ·{" "}
                          {turn.answerable ? "ANSWERABLE" : `REFUSED (${turn.status})`}
                        </span>
                        <span className="text-muted-foreground">
                          {new Date(turn.created_at).toLocaleString()}
                          {turn.model_name ? ` · ${turn.model_name}` : ""}
                        </span>
                      </div>

                      <div>
                        <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                          Question
                        </div>
                        <p className="mt-1 font-serif text-base font-medium text-foreground">
                          {turn.question}
                        </p>
                      </div>

                      <div>
                        <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                          {turn.answerable ? "Statutory Research Response" : "Refusal Notice"}
                        </div>
                        <p className="mt-1 text-sm leading-relaxed whitespace-pre-wrap text-foreground">
                          {turn.answer}
                        </p>
                      </div>

                      {turn.answerable && turn.claims.length > 0 && (
                        <div className="border-t border-border pt-3">
                          <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                            Claim-Level Reference Links
                          </div>
                          <ul className="mt-2 space-y-1.5 text-xs">
                            {turn.claims.map((claim, cIdx) => (
                              <li key={cIdx} className="leading-relaxed">
                                • {claim.text}{" "}
                                <span className="font-mono text-[11px] text-primary">
                                  [{claim.citation_ids.join(", ") || "no verified section linked"}]
                                </span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {turn.answerable && turn.citations.length > 0 && (
                        <div className="border-t border-border pt-3">
                          <div className="font-mono text-[10px] tracking-wider text-muted-foreground uppercase">
                            Verified Citations Attached to Turn
                          </div>
                          <ul className="mt-1.5 space-y-1 text-xs">
                            {turn.citations.map((cit) => (
                              <li key={cit.section_id} className="font-mono text-[11px]">
                                {cit.canonical_citation ||
                                  `[${cit.document_title}, ${cit.provision_number}, PDF pp. ${cit.page_start}–${cit.page_end}]`}{" "}
                                ({cit.section_id} · {cit.verification_status})
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}

                      {!turn.answerable && turn.closest_sections.length > 0 && (
                        <div className="border-t border-border pt-3">
                          <div className="font-mono text-[10px] tracking-wider text-warning uppercase">
                            Closest Statutory Suggestions (Research Directions Only — Not Verified
                            Citations)
                          </div>
                          <ul className="mt-1.5 space-y-1 text-xs">
                            {turn.closest_sections.map((cs) => (
                              <li key={cs.section_id}>
                                <span className="font-mono font-medium">{cs.section_id}</span> —{" "}
                                {cs.document_title}, {cs.provision_type} {cs.provision_number}
                                {cs.heading ? ` (${cs.heading})` : ""} · PDF pp. {cs.page_start}–
                                {cs.page_end}
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Verified Statutory References */}
            <section className="space-y-3">
              <h2 className="border-b border-border pb-2 font-serif text-xl font-semibold text-foreground">
                2. Verified Statutory References ({referenceList.length})
              </h2>
              {referenceList.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No verified statutory references were attached to answers in this thread.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {referenceList.map((ref) => (
                    <div
                      key={ref.section_id}
                      className="print-card rounded-sm border border-border bg-background p-3.5 text-xs"
                    >
                      <div className="font-mono font-semibold text-foreground">
                        {ref.canonical_citation ||
                          `[${ref.document_title}, Provision ${ref.provision_number}, PDF pp. ${ref.page_start}–${ref.page_end}]`}
                      </div>
                      <div className="mt-1 text-muted-foreground">
                        {ref.document_title} · Provision {ref.provision_number}
                        {ref.heading ? ` — ${ref.heading}` : ""} · PDF{" "}
                        {ref.page_start === ref.page_end
                          ? `p. ${ref.page_start}`
                          : `pp. ${ref.page_start}–${ref.page_end}`}
                      </div>
                      <div className="mt-1 font-mono text-[11px] text-foreground">
                        Status: {ref.verification_status} · ID: {ref.section_id}
                      </div>
                      <div className="mt-1 text-[11px] text-muted-foreground">
                        Official URL:{" "}
                        <a href={ref.official_url} target="_blank" rel="noreferrer">
                          {ref.official_url}
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Pinned Material */}
            <section className="space-y-3">
              <h2 className="border-b border-border pb-2 font-serif text-xl font-semibold text-foreground">
                3. Pinned Provisions &amp; Answers ({thread.pins.length})
              </h2>
              {thread.pins.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No items are pinned in this research thread.
                </p>
              ) : (
                <div className="space-y-3">
                  {thread.pins.map((pin) => (
                    <div
                      key={pin.id}
                      className="print-card rounded-sm border border-border bg-background p-4 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                        <span className="font-semibold uppercase">
                          {pin.target_type === "section" ? "Pinned Provision" : "Pinned Answer"}
                          {pin.suggestion_only ? " (Suggestion Only — Unverified)" : ""}
                        </span>
                        <span className="text-muted-foreground">
                          Pinned {new Date(pin.created_at).toLocaleString()}
                        </span>
                      </div>
                      <div className="mt-1.5 text-sm font-semibold text-foreground">
                        {pin.title}
                      </div>
                      {pin.canonical_citation && (
                        <div className="mt-0.5 font-mono text-[11px] text-primary">
                          {pin.canonical_citation}
                        </div>
                      )}
                      {pin.note && (
                        <div className="mt-1.5 rounded-sm border border-border bg-card p-2 text-xs">
                          Note: {pin.note}
                        </div>
                      )}
                      {pin.excerpt && (
                        <p className="mt-1.5 leading-relaxed whitespace-pre-wrap text-muted-foreground">
                          {pin.excerpt}
                        </p>
                      )}
                      {pin.official_url && (
                        <div className="mt-1 font-mono text-[11px] text-muted-foreground">
                          Source: {pin.official_url}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            {/* Responsible-Use Notice */}
            <footer className="print-card rounded-sm border border-border bg-background p-4 text-xs leading-relaxed text-muted-foreground">
              <div className="font-mono text-[10px] font-semibold tracking-wider text-foreground uppercase">
                Responsible-Use &amp; Citation Integrity Notice
              </div>
              <p className="mt-1.5">
                This note was generated by NIYAM as an AI-assisted statutory research reference and
                does not constitute personalized legal advice or formal legal counsel.
              </p>
              <p className="mt-1">
                A &ldquo;verified source reference&rdquo; confirms only that the cited provision ID,
                document identity, and PDF page range match stored statutory records in SQLite; it
                does not constitute independent verification of legal interpretation or current
                commencement status beyond stored corpus metadata. Closest-section suggestions are
                labeled separately and do not support refused queries.
              </p>
            </footer>
          </article>
        ) : null}
      </div>
    </div>
  );
}
