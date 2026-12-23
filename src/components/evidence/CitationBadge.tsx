import { AlertTriangle, CheckCircle2, ShieldAlert } from "lucide-react";

import { cn } from "@/lib/utils";

interface CitationBadgeProps {
  sectionId: string;
  label: string;
  verificationStatus?: string;
  onClick?: () => void;
}

export function CitationBadge({
  sectionId,
  label,
  verificationStatus = "verified_source_reference",
  onClick,
}: CitationBadgeProps) {
  const isVerified = verificationStatus === "verified_source_reference";

  return (
    <button
      type="button"
      onClick={onClick}
      title={
        isVerified
          ? `Source reference verified (${sectionId})`
          : `Verification status: ${verificationStatus}`
      }
      className={cn(
        "inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 font-mono text-[11px] transition-colors",
        isVerified
          ? "border-primary/30 bg-accent text-accent-foreground hover:border-primary/50 hover:bg-primary/10"
          : verificationStatus === "missing_source" || verificationStatus === "invalid_identifier"
            ? "border-destructive/30 bg-destructive/10 text-destructive"
            : "border-warning/35 bg-gold-soft text-warning",
      )}
    >
      {isVerified ? (
        <CheckCircle2 className="h-3 w-3 shrink-0 text-success" />
      ) : verificationStatus === "missing_source" || verificationStatus === "invalid_identifier" ? (
        <ShieldAlert className="h-3 w-3 shrink-0" />
      ) : (
        <AlertTriangle className="h-3 w-3 shrink-0" />
      )}
      <span>{label}</span>
    </button>
  );
}
