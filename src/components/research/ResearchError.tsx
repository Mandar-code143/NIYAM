import { AlertCircle, WifiOff } from "lucide-react";

interface ResearchErrorProps {
  message: string;
  isOffline: boolean;
}

export function ResearchError({ message, isOffline }: ResearchErrorProps) {
  return (
    <div className="rounded-sm border border-destructive/30 bg-card p-5">
      <div className="flex items-start gap-3">
        <div className="mt-0.5 rounded-sm bg-destructive/10 p-2 text-destructive">
          {isOffline ? <WifiOff className="h-4 w-4" /> : <AlertCircle className="h-4 w-4" />}
        </div>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold text-foreground">
            {isOffline ? "Backend offline — query was not executed" : "Research request failed"}
          </h3>
          <p className="mt-1 text-sm text-muted-foreground">{message}</p>
          {isOffline && (
            <div className="mt-3 rounded-sm border border-border bg-background p-3 font-mono text-xs text-muted-foreground">
              Start the FastAPI backend locally:{" "}
              <span className="text-foreground">
                uvicorn app.main:app --app-dir backend --port 8000
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
