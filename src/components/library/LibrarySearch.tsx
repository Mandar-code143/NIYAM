import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Search, X } from "lucide-react";
import { useEffect, useState } from "react";

import { ApiClientError, searchLibraryProvisions, type DocumentResponse } from "@/lib/api";

interface LibrarySearchProps {
  documents: DocumentResponse[];
  onSelectResult: (documentId: string, sectionId: string) => void;
}

const SEARCH_PAGE_SIZE = 10;

export function LibrarySearch({ documents, onSelectResult }: LibrarySearchProps) {
  const [rawQuery, setRawQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [documentFilter, setDocumentFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [offset, setOffset] = useState(0);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(rawQuery.trim());
      setOffset(0);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [rawQuery]);

  const activeQuery = debouncedQuery;
  const searchQuery = useQuery({
    queryKey: ["library-search", activeQuery, documentFilter, typeFilter, offset],
    queryFn: ({ signal }) =>
      searchLibraryProvisions(
        {
          q: activeQuery,
          ...(documentFilter ? { documentId: documentFilter } : {}),
          ...(typeFilter ? { provisionType: typeFilter } : {}),
          limit: SEARCH_PAGE_SIZE,
          offset,
        },
        signal,
      ),
    enabled: activeQuery.length > 0,
    retry: false,
  });

  const isOffline =
    searchQuery.isError &&
    (!(searchQuery.error instanceof ApiClientError) || searchQuery.error.isOffline);

  const items = searchQuery.data?.items ?? [];
  const total = searchQuery.data?.total ?? 0;

  return (
    <section
      aria-label="Global statutory library search"
      className="rounded-sm border border-border bg-card p-5"
    >
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center">
        <div className="relative flex-1">
          <Search
            className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted-foreground"
            strokeWidth={1.75}
          />
          <input
            type="search"
            value={rawQuery}
            maxLength={200}
            onChange={(e) => setRawQuery(e.target.value)}
            placeholder="Search across all 4 statutes by section/rule number (e.g. 43A), heading, or statutory text…"
            aria-label="Search statutory provisions across all documents"
            className="h-10 w-full rounded-sm border border-border-strong bg-background pr-9 pl-10 text-sm text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none"
          />
          {rawQuery && (
            <button
              type="button"
              onClick={() => {
                setRawQuery("");
                setDebouncedQuery("");
                setOffset(0);
              }}
              aria-label="Clear library search"
              className="absolute top-1/2 right-2.5 -translate-y-1/2 rounded-sm p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Filter search by statutory document"
            value={documentFilter}
            onChange={(e) => {
              setDocumentFilter(e.target.value);
              setOffset(0);
            }}
            className="h-10 rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
          >
            <option value="">All 4 instruments</option>
            {documents.map((doc) => (
              <option key={doc.id} value={doc.id}>
                {doc.short_title}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter search by provision type"
            value={typeFilter}
            onChange={(e) => {
              setTypeFilter(e.target.value);
              setOffset(0);
            }}
            className="h-10 rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
          >
            <option value="">All provision types</option>
            <option value="section">Sections</option>
            <option value="rule">Rules</option>
            <option value="schedule">Schedules</option>
          </select>
        </div>
      </div>

      {activeQuery && (
        <div className="mt-4 border-t border-border pt-4">
          {searchQuery.isPending ? (
            <div className="py-6 text-center font-mono text-xs text-muted-foreground">
              Searching statutory library for &ldquo;{activeQuery}&rdquo;…
            </div>
          ) : searchQuery.isError ? (
            <div className="rounded-sm border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive">
              {isOffline
                ? "Backend service is offline; global library search requires the FastAPI server."
                : searchQuery.error instanceof Error
                  ? searchQuery.error.message
                  : "Library search failed."}
            </div>
          ) : items.length === 0 ? (
            <div className="rounded-sm border border-border bg-background p-5 text-center text-xs text-muted-foreground">
              No statutory provisions matched &ldquo;{activeQuery}&rdquo; under the current filters.
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between font-mono text-[11px] text-muted-foreground">
                <span>
                  {total} matching provision{total === 1 ? "" : "s"} across corpus
                </span>
                <span>
                  Showing {offset + 1}–{Math.min(offset + SEARCH_PAGE_SIZE, total)} of {total}
                </span>
              </div>

              <div className="divide-y divide-border rounded-sm border border-border bg-background">
                {items.map((item) => (
                  <button
                    key={item.section_id}
                    type="button"
                    onClick={() => onSelectResult(item.document_id, item.section_id)}
                    className="flex w-full items-start justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-accent/50"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-xs font-medium text-primary">
                          {item.document_short_title} · {item.provision_type.toUpperCase()}{" "}
                          {item.provision_number}
                        </span>
                        <span className="font-mono text-[11px] text-muted-foreground">
                          {item.page_start === item.page_end
                            ? `PDF p. ${item.page_start}`
                            : `PDF pp. ${item.page_start}–${item.page_end}`}
                        </span>
                        <span className="rounded-sm bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                          {item.section_id}
                        </span>
                      </div>
                      <div className="mt-1 text-sm font-medium text-foreground">
                        {item.heading || item.hierarchy_path}
                      </div>
                      <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted-foreground">
                        {item.match_excerpt}
                      </p>
                    </div>
                    <ArrowUpRight className="mt-1 h-4 w-4 shrink-0 text-muted-foreground" />
                  </button>
                ))}
              </div>

              {total > SEARCH_PAGE_SIZE && (
                <div className="flex items-center justify-end gap-2">
                  <button
                    type="button"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - SEARCH_PAGE_SIZE))}
                    className="rounded-sm border border-border bg-background px-3 py-1 font-mono text-xs hover:bg-muted disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={offset + SEARCH_PAGE_SIZE >= total}
                    onClick={() => setOffset(offset + SEARCH_PAGE_SIZE)}
                    className="rounded-sm border border-border bg-background px-3 py-1 font-mono text-xs hover:bg-muted disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
