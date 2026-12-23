interface SourceExcerptProps {
  text: string;
  maxChars?: number;
}

export function SourceExcerpt({ text, maxChars = 320 }: SourceExcerptProps) {
  const trimmed = text.trim();
  const excerpt = trimmed.length > maxChars ? `${trimmed.slice(0, maxChars).trimEnd()}…` : trimmed;

  return (
    <blockquote className="border-l-2 border-border-strong pl-3 font-serif text-[14px] leading-relaxed text-foreground/90">
      {excerpt}
    </blockquote>
  );
}
