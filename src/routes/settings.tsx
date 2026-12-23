import { useQuery } from "@tanstack/react-query";
import { createFileRoute } from "@tanstack/react-router";
import { Activity, AlertTriangle, CheckCircle2, Cpu } from "lucide-react";
import { useState } from "react";

import { useAuth } from "@/components/auth/AuthContext";
import { AppShell } from "@/components/layout/AppShell";
import { ResearchError } from "@/components/research/ResearchError";
import { ApiClientError, getLlmSettings, getUsageSummary, listMatters, listUsers } from "@/lib/api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [{ title: "Settings & Usage — NIYAM Statutory Workstation" }],
  }),
  component: SettingsAndUsagePage,
});

function formatNullableNum(val: number | null | undefined, suffix = ""): string {
  if (val === null || val === undefined || Number.isNaN(val)) return "Unavailable";
  return `${val}${suffix}`;
}

function SettingsAndUsagePage() {
  const auth = useAuth();
  const [filterMatterId, setFilterMatterId] = useState("");
  const [filterUserId, setFilterUserId] = useState("");
  const isAdmin = auth.user?.role === "administrator";

  const settingsQuery = useQuery({
    queryKey: ["llm-settings"],
    queryFn: ({ signal }) => getLlmSettings(signal),
    retry: false,
  });

  const mattersQuery = useQuery({
    queryKey: ["matters"],
    queryFn: ({ signal }) => listMatters(signal),
    retry: false,
  });

  const usersQuery = useQuery({
    queryKey: ["admin-users"],
    queryFn: ({ signal }) => listUsers(signal),
    enabled: isAdmin,
    retry: false,
  });

  const usageQuery = useQuery({
    queryKey: ["llm-usage-summary", filterMatterId, filterUserId],
    queryFn: ({ signal }) =>
      getUsageSummary(
        {
          limit: 50,
          ...(filterMatterId ? { matterId: filterMatterId } : {}),
          ...(isAdmin && filterUserId ? { userId: filterUserId } : {}),
        },
        signal,
      ),
    retry: false,
  });

  const isOffline =
    (settingsQuery.isError &&
      (!(settingsQuery.error instanceof ApiClientError) || settingsQuery.error.isOffline)) ||
    (usageQuery.isError &&
      (!(usageQuery.error instanceof ApiClientError) || usageQuery.error.isOffline));

  const llm = settingsQuery.data;
  const usage = usageQuery.data;

  return (
    <AppShell title="Settings & Usage" breadcrumb="Configuration">
      <div className="space-y-6">
        <div className="border-b border-border pb-4">
          <div className="font-mono text-[11px] font-medium tracking-[0.16em] text-primary uppercase">
            Model Endpoint &amp; Telemetry
          </div>
          <h1 className="mt-1 font-serif text-3xl font-semibold text-foreground">
            LLM Provider Configuration &amp; Usage Logs
          </h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Inspect active server-side provider settings (API keys never leave the backend) and
            monitor token usage, request failures, and generation latency.
          </p>
        </div>

        {isOffline ? (
          <ResearchError
            isOffline={true}
            message="Connect the Python FastAPI service to view LLM configuration and usage logs."
          />
        ) : (
          <>
            {llm && (
              <section className="rounded-sm border border-border bg-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
                  <div className="flex items-center gap-2">
                    <Cpu className="h-4 w-4 text-primary" />
                    <h2 className="font-serif text-lg font-medium text-foreground">
                      Active Provider Endpoint
                    </h2>
                  </div>
                  <span
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-sm border px-2.5 py-0.5 font-mono text-[11px]",
                      llm.configured && llm.config_valid
                        ? "border-primary/30 bg-accent text-success"
                        : "border-warning/35 bg-gold-soft text-warning",
                    )}
                  >
                    {llm.configured && llm.config_valid ? (
                      <CheckCircle2 className="h-3.5 w-3.5" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5" />
                    )}
                    {llm.configured && llm.config_valid
                      ? "Configured & Valid"
                      : llm.config_valid
                        ? "Credentials Missing"
                        : "Invalid Configuration"}
                  </span>
                </div>

                <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Provider
                    </div>
                    <div className="mt-1 font-mono text-sm font-semibold text-foreground">
                      {llm.provider}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Model
                    </div>
                    <div className="mt-1 font-mono text-xs font-semibold text-foreground">
                      {llm.model || "Unset"}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Endpoint Base URL
                    </div>
                    <div className="mt-1 truncate font-mono text-xs text-foreground">
                      {llm.base_url || "Default Google Gen AI SDK"}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Masked Key Status
                    </div>
                    <div className="mt-1 font-mono text-xs text-foreground">
                      {llm.masked_api_key || "Not set"}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Timeout
                    </div>
                    <div className="mt-1 font-mono text-xs text-foreground">
                      {llm.timeout_seconds}s
                    </div>
                  </div>
                </div>

                {llm.config_error && (
                  <div className="mt-3 rounded-sm border border-warning/35 bg-gold-soft px-3 py-2 text-xs text-warning">
                    {llm.config_error}
                  </div>
                )}
              </section>
            )}

            {usage && (
              <section className="space-y-4 rounded-sm border border-border bg-card p-5">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
                  <div className="flex items-center gap-2">
                    <Activity className="h-4 w-4 text-primary" />
                    <h2 className="font-serif text-lg font-medium text-foreground">
                      Usage &amp; Latency Telemetry
                    </h2>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <select
                      aria-label="Filter telemetry by matter"
                      value={filterMatterId}
                      onChange={(e) => setFilterMatterId(e.target.value)}
                      className="h-8 rounded-sm border border-border-strong bg-background px-2 font-mono text-[11px]"
                    >
                      <option value="">All accessible matters</option>
                      {(mattersQuery.data ?? []).map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                    {isAdmin && (
                      <select
                        aria-label="Filter telemetry by user"
                        value={filterUserId}
                        onChange={(e) => setFilterUserId(e.target.value)}
                        className="h-8 rounded-sm border border-border-strong bg-background px-2 font-mono text-[11px]"
                      >
                        <option value="">All users</option>
                        {(usersQuery.data ?? []).map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.username} ({u.role})
                          </option>
                        ))}
                      </select>
                    )}
                  </div>
                </div>

                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Total Requests
                    </div>
                    <div className="mt-1 font-mono text-xl font-semibold text-foreground">
                      {usage.total_requests}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Success / Failed
                    </div>
                    <div className="mt-1 font-mono text-sm font-semibold">
                      <span className="text-success">{usage.successful_requests} ok</span>
                      {" / "}
                      <span className="text-destructive">{usage.failed_requests} fail</span>
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Known Tokens
                    </div>
                    <div className="mt-1 font-mono text-sm font-semibold text-foreground">
                      {formatNullableNum(usage.known_total_tokens)}
                    </div>
                    <div className="font-mono text-[10px] text-muted-foreground">
                      {usage.requests_with_usage_metadata} with /{" "}
                      {usage.requests_without_usage_metadata} w/o metadata
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      Avg / P50 Gen Latency
                    </div>
                    <div className="mt-1 font-mono text-sm font-semibold text-foreground">
                      {formatNullableNum(usage.avg_generation_latency_ms, " ms")} /{" "}
                      {formatNullableNum(usage.p50_generation_latency_ms, " ms")}
                    </div>
                  </div>
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="font-mono text-[10px] text-muted-foreground uppercase">
                      P95 Gen Latency
                    </div>
                    <div className="mt-1 font-mono text-sm font-semibold text-foreground">
                      {formatNullableNum(usage.p95_generation_latency_ms, " ms")}
                    </div>
                  </div>
                </div>

                {usage.provider_breakdown.length > 0 && (
                  <div className="rounded-sm border border-border bg-background p-3">
                    <div className="mb-2 font-mono text-[10px] text-muted-foreground uppercase">
                      Provider / Model Breakdown
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full border-collapse text-left font-mono text-[11px]">
                        <thead className="text-[10px] text-muted-foreground uppercase">
                          <tr>
                            <th className="border-b border-border px-2 py-1">Provider</th>
                            <th className="border-b border-border px-2 py-1">Model</th>
                            <th className="border-b border-border px-2 py-1">Requests</th>
                            <th className="border-b border-border px-2 py-1">OK / Fail</th>
                            <th className="border-b border-border px-2 py-1">Known Tokens</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {usage.provider_breakdown.map((b) => (
                            <tr key={`${b.provider}:${b.model_name}`}>
                              <td className="px-2 py-1.5 text-foreground">{b.provider}</td>
                              <td className="px-2 py-1.5 text-foreground">{b.model_name}</td>
                              <td className="px-2 py-1.5 text-muted-foreground">{b.requests}</td>
                              <td className="px-2 py-1.5">
                                <span className="text-success">{b.successful}</span> /{" "}
                                <span className="text-destructive">{b.failed}</span>
                              </td>
                              <td className="px-2 py-1.5 text-muted-foreground">
                                {b.requests_with_tokens > 0
                                  ? `${b.known_total_tokens} (${b.requests_with_tokens} reqs)`
                                  : "Unavailable"}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {usage.logs.length > 0 ? (
                  <div className="max-h-[380px] overflow-auto rounded-sm border border-border">
                    <table className="w-full border-collapse text-left text-xs">
                      <thead className="sticky top-0 bg-muted/90 font-mono text-[10px] text-muted-foreground uppercase">
                        <tr>
                          <th className="border-b border-border px-3 py-2">Timestamp</th>
                          <th className="border-b border-border px-3 py-2">Provider / Model</th>
                          <th className="border-b border-border px-3 py-2">Tokens (P / C / T)</th>
                          <th className="border-b border-border px-3 py-2">Retrieval / Gen</th>
                          <th className="border-b border-border px-3 py-2">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border bg-background">
                        {usage.logs.map((row) => (
                          <tr key={row.id}>
                            <td className="px-3 py-2 font-mono text-[11px] text-muted-foreground">
                              {new Date(row.created_at).toLocaleString()}
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-foreground">
                              {row.provider} · {row.model_name}
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-muted-foreground">
                              {row.prompt_tokens ?? "null"} / {row.completion_tokens ?? "null"} /{" "}
                              {row.total_tokens ?? "null"}
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-muted-foreground">
                              {row.retrieval_latency_ms} ms / {row.generation_latency_ms} ms
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px]">
                              {row.success ? (
                                <span className="text-success">success</span>
                              ) : (
                                <span className="text-destructive">
                                  {row.error_category || "failed"}
                                </span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-xs text-muted-foreground">
                    No LLM generation requests recorded yet.
                  </p>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
