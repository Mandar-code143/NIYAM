import { ResearchAnswer } from "@/components/research/ResearchAnswer";
import type { ResearchResponse, ThreadAnswerResponse } from "@/lib/api";

interface ThreadMessageProps {
  turn: ThreadAnswerResponse;
  index: number;
  onSelectCitation: (sectionId: string, verificationStatus?: string) => void;
  onPinAnswer: (answerId: string) => void;
  onPinSection: (sectionId: string, suggestionOnly?: boolean) => void;
  isAnswerPinned: boolean;
  pinnedSectionIds: Set<string>;
  isPinBusy: boolean;
}

function toResearchResponse(turn: ThreadAnswerResponse): ResearchResponse {
  return {
    answer_id: turn.id,
    thread_id: turn.thread_id ?? null,
    answerable: turn.answerable,
    answer: turn.answer,
    claims: turn.claims,
    citations: turn.citations,
    evidence: [],
    refusal_reason: turn.refusal_reason ?? (turn.answerable ? null : turn.status),
    refusal_message: turn.answerable ? null : turn.answer,
    closest_sections: turn.closest_sections,
    retrieval: turn.retrieval,
    processing: {
      status: turn.status,
      model: turn.model_name ?? null,
    },
    created_at: turn.created_at,
  };
}

export function ThreadMessage({
  turn,
  index,
  onSelectCitation,
  onPinAnswer,
  onPinSection,
  isAnswerPinned,
  pinnedSectionIds,
  isPinBusy,
}: ThreadMessageProps) {
  return (
    <div className="space-y-2.5">
      <div className="rounded-sm border border-border bg-background px-4 py-3">
        <div className="flex items-center justify-between gap-2 font-mono text-[10px] tracking-[0.12em] text-muted-foreground uppercase">
          <span>Query #{index + 1}</span>
          <span>{new Date(turn.created_at).toLocaleString()}</span>
        </div>
        <p className="mt-1 font-serif text-base font-medium text-foreground">{turn.question}</p>
      </div>

      <ResearchAnswer
        result={toResearchResponse(turn)}
        onSelectCitation={onSelectCitation}
        onPinAnswer={onPinAnswer}
        isAnswerPinned={isAnswerPinned}
        onPinSection={onPinSection}
        pinnedSectionIds={pinnedSectionIds}
        isPinBusy={isPinBusy}
      />
    </div>
  );
}
