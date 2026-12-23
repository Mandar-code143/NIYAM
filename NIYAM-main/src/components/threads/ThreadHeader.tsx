import { Link } from "@tanstack/react-router";
import { Check, Pencil, Printer, X } from "lucide-react";
import { useState, type FormEvent } from "react";

import type { ThreadDetailResponse } from "@/lib/api";

interface ThreadHeaderProps {
  thread: ThreadDetailResponse;
  isRenaming: boolean;
  onRename: (nextTitle: string) => Promise<void> | void;
}

export function ThreadHeader({ thread, isRenaming, onRename }: ThreadHeaderProps) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(thread.title);

  const handleSave = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = draft.trim();
    if (!cleaned || isRenaming) return;
    await onRename(cleaned);
    setEditing(false);
  };

  return (
    <header className="rounded-sm border border-border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="font-mono text-[10px] tracking-[0.14em] text-primary uppercase">
            Research Thread · {thread.id.slice(0, 8)}
          </div>

          {editing ? (
            <form
              onSubmit={(e) => void handleSave(e)}
              className="mt-2 flex flex-wrap items-center gap-2"
            >
              <input
                type="text"
                aria-label="Rename research thread"
                value={draft}
                maxLength={200}
                onChange={(e) => setDraft(e.target.value)}
                className="h-9 min-w-[240px] flex-1 rounded-sm border border-border-strong bg-background px-3 text-sm text-foreground focus:border-primary focus:outline-none"
              />
              <button
                type="submit"
                disabled={!draft.trim() || isRenaming}
                aria-label="Save thread title"
                className="inline-flex items-center gap-1 rounded-sm bg-primary px-3 py-1.5 font-mono text-xs text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
              >
                <Check className="h-3.5 w-3.5" />
                Save
              </button>
              <button
                type="button"
                onClick={() => {
                  setDraft(thread.title);
                  setEditing(false);
                }}
                aria-label="Cancel thread rename"
                className="inline-flex items-center gap-1 rounded-sm border border-border bg-background px-2.5 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground"
              >
                <X className="h-3.5 w-3.5" />
                Cancel
              </button>
            </form>
          ) : (
            <div className="mt-1 flex flex-wrap items-center gap-2">
              <h1 className="font-serif text-2xl font-semibold text-foreground">{thread.title}</h1>
              <button
                type="button"
                onClick={() => {
                  setDraft(thread.title);
                  setEditing(true);
                }}
                aria-label="Rename thread"
                className="rounded-sm border border-border bg-background p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
              >
                <Pencil className="h-3.5 w-3.5" />
              </button>
            </div>
          )}

          <div className="mt-2 flex flex-wrap items-center gap-3 font-mono text-[11px] text-muted-foreground">
            <span>
              {thread.answer_count} saved {thread.answer_count === 1 ? "query" : "queries"}
            </span>
            <span>·</span>
            <span>{thread.pins.length} pinned</span>
            <span>·</span>
            <span>Updated {new Date(thread.updated_at).toLocaleString()}</span>
          </div>
        </div>

        <Link
          to="/threads/$threadId/print"
          params={{ threadId: thread.id }}
          className="inline-flex items-center gap-1.5 rounded-sm border border-border bg-background px-3 py-2 font-mono text-xs text-foreground transition-colors hover:border-primary/40 hover:bg-accent"
        >
          <Printer className="h-3.5 w-3.5 text-primary" />
          Print / Save PDF Note
        </Link>
      </div>
    </header>
  );
}
