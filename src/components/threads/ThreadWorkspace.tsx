import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Loader2, MessageSquarePlus, Search } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ResearchError } from "@/components/research/ResearchError";
import { ResearchLoading } from "@/components/research/ResearchLoading";
import {
  ApiClientError,
  askResearchQuestion,
  pinThreadItem,
  renameThread,
  unpinThreadItem,
  type ThreadDetailResponse,
} from "@/lib/api";
import { PinnedItems } from "./PinnedItems";
import { ThreadHeader } from "./ThreadHeader";
import { ThreadMessage } from "./ThreadMessage";

interface ThreadWorkspaceProps {
  thread: ThreadDetailResponse;
  isOffline: boolean;
  onSelectCitation: (sectionId: string, verificationStatus?: string) => void;
}

export function ThreadWorkspace({ thread, isOffline, onSelectCitation }: ThreadWorkspaceProps) {
  const queryClient = useQueryClient();
  const [question, setQuestion] = useState("");
  const [pinError, setPinError] = useState<string | null>(null);
  const [unpinningId, setUnpinningId] = useState<string | null>(null);

  const invalidateThread = async () => {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["thread-detail", thread.id] }),
      queryClient.invalidateQueries({ queryKey: ["threads"] }),
    ]);
  };

  const askMutation = useMutation({
    mutationFn: (q: string) => askResearchQuestion(q, thread.id),
    onSuccess: async () => {
      setQuestion("");
      await invalidateThread();
    },
  });

  const renameMutation = useMutation({
    mutationFn: (title: string) => renameThread(thread.id, title),
    onSuccess: async () => {
      await invalidateThread();
    },
  });

  const pinMutation = useMutation({
    mutationFn: (payload: {
      target_type: "answer" | "section";
      answer_id?: string | null;
      section_id?: string | null;
      suggestion_only?: boolean;
    }) => pinThreadItem(thread.id, payload),
    onMutate: () => setPinError(null),
    onSuccess: async () => {
      await invalidateThread();
    },
    onError: (err) => {
      setPinError(err instanceof Error ? err.message : "Failed to pin item.");
    },
  });

  const unpinMutation = useMutation({
    mutationFn: (pinId: string) => unpinThreadItem(thread.id, pinId),
    onMutate: (pinId) => {
      setPinError(null);
      setUnpinningId(pinId);
    },
    onSettled: () => setUnpinningId(null),
    onSuccess: async () => {
      await invalidateThread();
    },
    onError: (err) => {
      setPinError(err instanceof Error ? err.message : "Failed to remove pin.");
    },
  });

  const pinnedAnswerIds = new Set(
    thread.pins.filter((p) => p.target_type === "answer" && p.answer_id).map((p) => p.answer_id!),
  );
  const pinnedSectionIds = new Set(
    thread.pins
      .filter((p) => p.target_type === "section" && p.section_id)
      .map((p) => p.section_id!),
  );

  const handleAsk = (e: FormEvent) => {
    e.preventDefault();
    const cleaned = question.trim();
    if (!cleaned || askMutation.isPending || isOffline) return;
    askMutation.mutate(cleaned);
  };

  return (
    <div className="space-y-6">
      <ThreadHeader
        thread={thread}
        isRenaming={renameMutation.isPending}
        onRename={async (nextTitle) => {
          await renameMutation.mutateAsync(nextTitle);
        }}
      />

      {renameMutation.isError && (
        <div className="rounded-sm border border-destructive/30 bg-destructive/10 p-3 text-xs text-destructive">
          {renameMutation.error instanceof Error
            ? renameMutation.error.message
            : "Could not rename thread."}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        <div className="space-y-5 lg:col-span-8">
          {thread.answers.length === 0 ? (
            <section className="rounded-sm border border-border bg-card p-8 text-center">
              <MessageSquarePlus
                className="mx-auto h-7 w-7 text-muted-foreground/70"
                strokeWidth={1.5}
              />
              <h2 className="mt-3 font-serif text-lg font-medium text-foreground">
                Start this research thread
              </h2>
              <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
                Ask your first statutory question below. Every question, answer, verified citation,
                and refusal is saved to SQLite under this thread and survives reloads.
              </p>
            </section>
          ) : (
            <div className="space-y-6">
              {thread.answers.map((turn, idx) => (
                <ThreadMessage
                  key={turn.id}
                  turn={turn}
                  index={idx}
                  onSelectCitation={onSelectCitation}
                  onPinAnswer={(ansId) =>
                    pinMutation.mutate({ target_type: "answer", answer_id: ansId })
                  }
                  onPinSection={(secId, suggestionOnly) =>
                    pinMutation.mutate({
                      target_type: "section",
                      section_id: secId,
                      suggestion_only: Boolean(suggestionOnly),
                    })
                  }
                  isAnswerPinned={pinnedAnswerIds.has(turn.id)}
                  pinnedSectionIds={pinnedSectionIds}
                  isPinBusy={pinMutation.isPending}
                />
              ))}
            </div>
          )}

          {askMutation.isPending && <ResearchLoading />}

          {askMutation.isError && (
            <ResearchError
              isOffline={askMutation.error instanceof ApiClientError && askMutation.error.isOffline}
              message={
                askMutation.error instanceof Error
                  ? askMutation.error.message
                  : "Unable to complete thread query."
              }
            />
          )}

          <section className="rounded-sm border border-border bg-card p-5">
            <form onSubmit={handleAsk}>
              <label
                htmlFor="thread-question-input"
                className="block font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase"
              >
                Ask a statutory question in this thread
              </label>
              <div className="mt-2 flex flex-col gap-2 sm:flex-row">
                <div className="relative flex-1">
                  <Search
                    className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                    strokeWidth={1.75}
                  />
                  <input
                    id="thread-question-input"
                    type="text"
                    value={question}
                    maxLength={2000}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Ask a follow-up question or lookup another section/rule..."
                    disabled={askMutation.isPending}
                    className="h-10 w-full rounded-sm border border-border-strong bg-background pr-3 pl-10 text-sm text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none disabled:opacity-60"
                  />
                </div>
                <button
                  type="submit"
                  disabled={!question.trim() || askMutation.isPending || isOffline}
                  className="inline-flex h-10 shrink-0 items-center justify-center gap-2 rounded-sm bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {askMutation.isPending ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      <span>Researching…</span>
                    </>
                  ) : (
                    <>
                      <span>Ask in thread</span>
                      <ArrowRight className="h-4 w-4" />
                    </>
                  )}
                </button>
              </div>
            </form>
          </section>
        </div>

        <div className="lg:col-span-4 lg:sticky lg:top-20">
          <PinnedItems
            pins={thread.pins}
            errorMessage={pinError}
            onInspectSection={(secId) => onSelectCitation(secId)}
            onUnpin={(pinId) => unpinMutation.mutate(pinId)}
            unpinningId={unpinningId}
          />
        </div>
      </div>
    </div>
  );
}
