import { AlertTriangle } from "lucide-react";

interface IngestionWarningsProps {
  warnings: string[];
}

export function IngestionWarnings({ warnings }: IngestionWarningsProps) {
  if (warnings.length === 0) return null;
  return (
    <div className="mt-3 rounded-sm border border-warning/30 bg-gold-soft p-3 text-xs text-warning">
      <div className="flex items-center gap-1.5 font-medium">
        <AlertTriangle className="h-3.5 w-3.5" />
        <span>Processing notices &amp; warnings</span>
      </div>
      <ul className="mt-1.5 list-disc space-y-1 pl-4">
        {warnings.map((warning, idx) => (
          <li key={idx}>{warning}</li>
        ))}
      </ul>
    </div>
  );
}
