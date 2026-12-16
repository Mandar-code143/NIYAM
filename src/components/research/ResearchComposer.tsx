import { ArrowRight, Loader2, Search } from "lucide-react";
import type { FormEvent } from "react";

const SUGGESTED_QUESTIONS = [
  "What does Section 43A of the Information Technology Act deal with?",
  "What are the provisions concerning sensitive personal data under the IT SPDI Rules?",
  "Explain Section 6 of the DPDP Act on consent.",
  "What are the reasonable security safeguards required under Rule 6 of the DPDP Rules, 2025?",
];

interface ResearchComposerProps {
  question: string;
  onChangeQuestion: (val: string) => void;
  onSubmitQuestion: (questionText: string) => void;
  isSubmitting: boolean;
  isOffline: boolean;
}

export function ResearchComposer({
  question,
  onChangeQuestion,
  onSubmitQuestion,
  isSubmitting,
  isOffline,
}: ResearchComposerProps) {
  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim() || isSubmitting || isOffline) return;
    onSubmitQuestion(question.trim());
  };

  return (
    <section className="rounded-sm border border-border bg-card p-6 lg:p-8">
      <div className="font-mono text-[11px] font-medium tracking-[0.18em] text-primary uppercase">
        Indian IT &amp; Data Protection Law
      </div>
      <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-foreground lg:text-4xl">
        Research the law. Trace every source.
      </h1>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-muted-foreground">
        Ask a statutory question and examine the provisions supporting the result.
      </p>

      <form onSubmit={handleSubmit} className="mt-6">
        <div className="flex flex-col gap-2 sm:flex-row">
          <div className="relative flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-muted-foreground"
              strokeWidth={1.75}
            />
            <input
              type="text"
              value={question}
              onChange={(e) => onChangeQuestion(e.target.value)}
              placeholder="Ask about a section, rule, obligation or provision..."
              aria-label="Legal research question"
              disabled={isSubmitting}
              className="h-11 w-full rounded-sm border border-border-strong bg-background pr-4 pl-10 text-sm text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none disabled:opacity-60"
            />
          </div>

          <button
            type="submit"
            disabled={!question.trim() || isSubmitting || isOffline}
            className="inline-flex h-11 shrink-0 items-center justify-center gap-2 rounded-sm bg-primary px-5 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                <span>Researching…</span>
              </>
            ) : (
              <>
                <span>Run research</span>
                <ArrowRight className="h-4 w-4" />
              </>
            )}
          </button>
        </div>
      </form>

      <div className="mt-5">
        <div className="font-mono text-[10px] tracking-[0.14em] text-muted-foreground uppercase">
          Suggested Statutory Queries
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((sample) => (
            <button
              key={sample}
              type="button"
              disabled={isSubmitting || isOffline}
              onClick={() => {
                onChangeQuestion(sample);
                onSubmitQuestion(sample);
              }}
              className="rounded-sm border border-border bg-background px-3 py-1.5 text-left text-xs text-foreground transition-colors hover:border-primary/40 hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
            >
              {sample}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
