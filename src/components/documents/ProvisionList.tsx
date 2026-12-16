import { ArrowUpRight, Search } from "lucide-react";

import type { SectionSummary } from "@/lib/api";
import { SourceStatus } from "./SourceStatus";

interface ProvisionListProps {
  items: SectionSummary[];
  total: number;
  search: string;
  onChangeSearch: (value: string) => void;
  offset: number;
  limit: number;
  onPageChange: (nextOffset: number) => void;
  isLoading: boolean;
  onSelectSection: (sectionId: string) => void;
}

export function ProvisionList({
  items,
  total,
  search,
  onChangeSearch,
  offset,
  limit,
  onPageChange,
  isLoading,
  onSelectSection,
}: ProvisionListProps) {
  const hasPrev = offset > 0;
  const hasNext = offset + limit < total;

  return (
    <div>
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            type="text"
            value={search}
            onChange={(e) => onChangeSearch(e.target.value)}
            placeholder="Filter by section/rule number or keyword…"
            aria-label="Filter provisions"
            className="h-9 w-full rounded-sm border border-border-strong bg-background pr-3 pl-9 text-xs text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none"
          />
        </div>
        <span className="font-mono text-xs text-muted-foreground">
          {total} provision{total === 1 ? "" : "s"}
        </span>
      </div>

      {isLoading ? (
        <div className="py-12 text-center text-xs text-muted-foreground">Loading provisions…</div>
      ) : items.length === 0 ? (
        <div className="py-12 text-center text-xs text-muted-foreground">
          No provisions found matching this filter. Run ingestion if this document has not been
          parsed yet.
        </div>
      ) : (
        <div className="mt-4 divide-y divide-border rounded-sm border border-border bg-background">
          {items.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectSection(item.id)}
              className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-accent/50"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-medium text-primary">
                    {item.provision_type.toUpperCase()} {item.provision_number}
                  </span>
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {item.page_start === item.page_end
                      ? `p. ${item.page_start}`
                      : `pp. ${item.page_start}–${item.page_end}`}
                  </span>
                  <SourceStatus status={item.parse_status} />
                </div>
                <div className="mt-1 truncate text-sm text-foreground">
                  {item.heading ?? item.hierarchy_path}
                </div>
              </div>
              <ArrowUpRight className="h-4 w-4 shrink-0 text-muted-foreground" />
            </button>
          ))}
        </div>
      )}

      {total > limit && (
        <div className="mt-3 flex items-center justify-between text-xs">
          <span className="font-mono text-muted-foreground">
            Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={!hasPrev}
              onClick={() => onPageChange(Math.max(0, offset - limit))}
              className="rounded-sm border border-border bg-background px-3 py-1 font-mono text-xs hover:bg-muted disabled:opacity-40"
            >
              Previous
            </button>
            <button
              type="button"
              disabled={!hasNext}
              onClick={() => onPageChange(offset + limit)}
              className="rounded-sm border border-border bg-background px-3 py-1 font-mono text-xs hover:bg-muted disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
