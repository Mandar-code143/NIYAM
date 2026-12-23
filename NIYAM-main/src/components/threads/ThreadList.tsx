import { Loader2, MessageSquare, Pin, Plus } from "lucide-react";
import { useState, type FormEvent } from "react";

import type { ThreadSummary } from "@/lib/api";
import { cn } from "@/lib/utils";

interface ThreadListProps {
  threads: ThreadSummary[];
  activeThreadId: string | null;
  isLoading: boolean;
  isCreating: boolean;
  onSelectThread: (threadId: string) => void;
  onCreateThread: (title: string) => Promise<void> | void;
}

export function ThreadList({
  threads,
  activeThreadId,
  isLoading,
  isCreating,
  onSelectThread,
  onCreateThread,
}: ThreadListProps) {
  const [newTitle, setNewTitle] = useState("");
  const [showCreator, setShowCreator] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = newTitle.trim();
    if (!cleaned || isCreating) return;
    await onCreateThread(cleaned);
    setNewTitle("");
    setShowCreator(false);
  };

  return (
    <section
      aria-label="Research threads list"
      className="rounded-sm border border-border bg-card p-4"
    >
      <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
        <div>
          <div className="font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
            Saved Sessions
          </div>
          <h2 className="mt-0.5 font-serif text-lg font-medium text-foreground">
            Research Threads
          </h2>
        </div>

        <button
          type="button"
          onClick={() => setShowCreator((v) => !v)}
          className="inline-flex items-center gap-1.5 rounded-sm bg-primary px-3 py-1.5 font-mono text-[11px] font-medium text-primary-foreground transition-colors hover:bg-primary/90"
        >
          <Plus className="h-3.5 w-3.5" />
          New thread
        </button>
      </div>

      {showCreator && (
        <form
          onSubmit={(e) => void handleSubmit(e)}
          className="mt-3 space-y-2 rounded-sm border border-border bg-background p-3"
        >
          <label
            htmlFor="new-thread-title"
            className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
          >
            Thread title
          </label>
          <input
            id="new-thread-title"
            type="text"
            value={newTitle}
            maxLength={200}
            onChange={(e) => setNewTitle(e.target.value)}
            placeholder="e.g. DPDP breach notification duties"
            className="h-9 w-full rounded-sm border border-border-strong bg-card px-3 text-xs text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none"
          />
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowCreator(false)}
              className="rounded-sm border border-border bg-card px-2.5 py-1 font-mono text-[11px] text-muted-foreground hover:text-foreground"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!newTitle.trim() || isCreating}
              className="inline-flex items-center gap-1 rounded-sm bg-primary px-3 py-1 font-mono text-[11px] font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            >
              {isCreating && <Loader2 className="h-3 w-3 animate-spin" />}
              Create
            </button>
          </div>
        </form>
      )}

      {isLoading ? (
        <div className="py-10 text-center font-mono text-xs text-muted-foreground">
          Loading saved threads…
        </div>
      ) : threads.length === 0 ? (
        <div className="py-8 text-center">
          <p className="text-xs font-medium text-foreground">No research threads yet</p>
          <p className="mt-1 text-[11px] text-muted-foreground">
            Create a thread to save multi-turn queries, citations, and pinned provisions.
          </p>
        </div>
      ) : (
        <div className="mt-3 max-h-[540px] space-y-2 overflow-y-auto pr-0.5">
          {threads.map((thread) => {
            const active = thread.id === activeThreadId;
            return (
              <button
                key={thread.id}
                type="button"
                onClick={() => onSelectThread(thread.id)}
                className={cn(
                  "w-full rounded-sm border p-3 text-left transition-colors",
                  active
                    ? "border-primary/60 bg-accent"
                    : "border-border bg-background hover:border-border-strong hover:bg-muted/50",
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-serif text-sm font-semibold leading-snug text-foreground">
                    {thread.title}
                  </span>
                </div>

                {thread.latest_question && (
                  <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground">
                    {thread.latest_question}
                  </p>
                )}

                <div className="mt-2 flex flex-wrap items-center gap-2 font-mono text-[10px] text-muted-foreground">
                  <span className="inline-flex items-center gap-1">
                    <MessageSquare className="h-3 w-3" />
                    {thread.answer_count} {thread.answer_count === 1 ? "turn" : "turns"}
                  </span>
                  <span>·</span>
                  <span className="inline-flex items-center gap-1">
                    <Pin className="h-3 w-3" />
                    {thread.pin_count} {thread.pin_count === 1 ? "pin" : "pins"}
                  </span>
                  <span>·</span>
                  <span>{new Date(thread.updated_at).toLocaleDateString()}</span>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
