import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2, Pin } from "lucide-react";
import { useState, type FormEvent } from "react";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { createThread, getThreads, pinThreadItem } from "@/lib/api";

interface PinToThreadDialogProps {
  open: boolean;
  targetLabel: string;
  sectionId: string | null;
  suggestionOnly?: boolean;
  onClose: () => void;
  onPinned?: (threadId: string) => void;
}

export function PinToThreadDialog({
  open,
  targetLabel,
  sectionId,
  suggestionOnly = false,
  onClose,
  onPinned,
}: PinToThreadDialogProps) {
  const queryClient = useQueryClient();
  const [selectedThreadId, setSelectedThreadId] = useState("");
  const [newThreadTitle, setNewThreadTitle] = useState("");
  const [note, setNote] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const threadsQuery = useQuery({
    queryKey: ["threads"],
    queryFn: ({ signal }) => getThreads({ limit: 50, offset: 0 }, signal),
    enabled: open,
    retry: false,
  });

  const threads = threadsQuery.data?.items ?? [];
  const activeSelection = selectedThreadId || threads[0]?.id || "__new__";

  const saveMutation = useMutation({
    mutationFn: async () => {
      if (!sectionId) return;
      let targetThreadId = activeSelection;
      if (activeSelection === "__new__") {
        const cleanedTitle = newThreadTitle.trim();
        if (!cleanedTitle) {
          throw new Error("Enter a title for the new research thread.");
        }
        const created = await createThread(cleanedTitle);
        targetThreadId = created.id;
      }
      await pinThreadItem(targetThreadId, {
        target_type: "section",
        section_id: sectionId,
        note: note.trim() || null,
        suggestion_only: suggestionOnly,
      });
      return targetThreadId;
    },
    onMutate: () => setErrorMsg(null),
    onSuccess: async (threadId) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["threads"] }),
        threadId
          ? queryClient.invalidateQueries({ queryKey: ["thread-detail", threadId] })
          : Promise.resolve(),
      ]);
      setNote("");
      setNewThreadTitle("");
      if (threadId && onPinned) onPinned(threadId);
      onClose();
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : "Could not pin provision.");
    },
  });

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (saveMutation.isPending) return;
    saveMutation.mutate();
  };

  return (
    <Dialog open={open} onOpenChange={(isOpen) => !isOpen && onClose()}>
      <DialogContent className="border-border bg-card text-foreground sm:max-w-md">
        <DialogHeader>
          <DialogTitle className="font-serif text-lg">Pin Provision to Thread</DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground">
            Choose an existing research thread or create a new one for{" "}
            <span className="font-mono text-foreground">{targetLabel}</span>.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          {errorMsg && (
            <div className="rounded-sm border border-destructive/30 bg-destructive/10 p-2.5 text-xs text-destructive">
              {errorMsg}
            </div>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor="pin-thread-select"
              className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
            >
              Destination Thread
            </label>
            <select
              id="pin-thread-select"
              value={activeSelection}
              onChange={(e) => setSelectedThreadId(e.target.value)}
              className="h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
            >
              {threads.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.title} ({t.answer_count} queries)
                </option>
              ))}
              <option value="__new__">+ Create a new research thread…</option>
            </select>
          </div>

          {activeSelection === "__new__" && (
            <div className="space-y-1.5">
              <label
                htmlFor="pin-new-thread-title"
                className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
              >
                New Thread Title
              </label>
              <input
                id="pin-new-thread-title"
                type="text"
                maxLength={200}
                value={newThreadTitle}
                onChange={(e) => setNewThreadTitle(e.target.value)}
                placeholder="e.g. Section 43A statutory analysis"
                className="h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
              />
            </div>
          )}

          <div className="space-y-1.5">
            <label
              htmlFor="pin-note-input"
              className="block font-mono text-[10px] tracking-wider text-muted-foreground uppercase"
            >
              Optional Research Note
            </label>
            <input
              id="pin-note-input"
              type="text"
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Why this provision matters for the note..."
              className="h-9 w-full rounded-sm border border-border-strong bg-background px-3 text-xs text-foreground focus:border-primary focus:outline-none"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-sm border border-border bg-background px-3 py-1.5 font-mono text-xs text-muted-foreground hover:text-foreground"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saveMutation.isPending || threadsQuery.isPending}
              className="inline-flex items-center gap-1.5 rounded-sm bg-primary px-3.5 py-1.5 font-mono text-xs font-medium text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
            >
              {saveMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Pin className="h-3.5 w-3.5" />
              )}
              Save Pin
            </button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  );
}
