export const API_BASE_URL =
  import.meta.env["VITE_API_BASE_URL"]?.replace(/\/+$/, "") || "http://localhost:8000/api";

export interface HealthResponse {
  status: string;
  database_connected: boolean;
  document_count: number;
  section_count: number;
  chunk_count: number;
  gemini_configured: boolean;
  llm_configured?: boolean;
  llm_provider?: string;
  auth_initialized?: boolean;
  app_version?: string;
}

export interface DocumentResponse {
  id: string;
  title: string;
  short_title: string;
  document_type: string;
  jurisdiction: string;
  year: number;
  issuing_authority: string;
  official_url: string;
  source_file_path: string | null;
  source_sha256: string | null;
  source_version: string | null;
  ingestion_status: string;
  extraction_status: string;
  provision_count: number;
  extracted_page_count: number;
  page_count: number | null;
  warnings: string[];
  is_custom_upload?: boolean;
  visibility?: string;
  uploaded_by_user_id?: string | null;
  source_format?: string;
  created_at: string;
  updated_at: string;
}

export interface AuthUser {
  id: string;
  username: string;
  email: string;
  full_name: string;
  role: "administrator" | "associate";
  is_active: boolean;
  is_demo?: boolean;
  created_at: string;
  last_login_at?: string | null;
}

export interface AuthSession {
  user: AuthUser;
  csrf_token: string;
  expires_at: string;
}

export interface AuthStatusResponse {
  setup_required: boolean;
  demo_mode?: boolean;
  app_version: string;
}

export interface MatterSummary {
  id: string;
  name: string;
  reference_code?: string | null;
  description?: string | null;
  owner_user_id: string;
  thread_count: number;
  created_at: string;
  updated_at: string;
}

export interface MatterMemberResponse {
  user_id: string;
  username: string;
  full_name: string;
  email: string;
  role: string;
}

export interface LlmSettingsResponse {
  provider: string;
  model: string;
  base_url?: string | null;
  timeout_seconds: number;
  configured: boolean;
  masked_api_key?: string | null;
  config_valid: boolean;
  config_error?: string | null;
  supported_providers: string[];
}

export interface UsageLogItem {
  id: string;
  user_id?: string | null;
  matter_id?: string | null;
  answer_id?: string | null;
  provider: string;
  model_name: string;
  prompt_tokens?: number | null;
  completion_tokens?: number | null;
  total_tokens?: number | null;
  retrieval_latency_ms: number;
  generation_latency_ms: number;
  total_latency_ms: number;
  success: boolean;
  error_category?: string | null;
  created_at: string;
}

export interface UsageSummaryResponse {
  total_requests: number;
  successful_requests: number;
  failed_requests: number;
  requests_with_usage_metadata: number;
  requests_without_usage_metadata: number;
  known_prompt_tokens?: number | null;
  known_completion_tokens?: number | null;
  known_total_tokens?: number | null;
  avg_generation_latency_ms?: number | null;
  p50_generation_latency_ms?: number | null;
  p95_generation_latency_ms?: number | null;
  avg_total_latency_ms?: number | null;
  p95_total_latency_ms?: number | null;
  provider_breakdown: Array<{
    provider: string;
    model_name: string;
    requests: number;
    successful: number;
    failed: number;
    known_total_tokens: number;
    requests_with_tokens: number;
  }>;
  logs: UsageLogItem[];
}

export interface SectionSummary {
  id: string;
  document_id: string;
  parent_section_id?: string | null;
  provision_type: string;
  provision_number: string;
  heading: string | null;
  part_name: string | null;
  chapter_name: string | null;
  hierarchy_path: string;
  page_start: number;
  page_end: number;
  parse_status: string;
  parse_confidence: number;
}

export interface SectionDetail extends SectionSummary {
  full_text: string;
  warnings: string[];
  document_title: string;
  official_url: string;
  source_sha256: string | null;
  source_version: string | null;
  canonical_citation?: string | null;
}

export interface SectionListResponse {
  document_id: string;
  total: number;
  limit: number;
  offset: number;
  items: SectionSummary[];
}

export interface LibrarySearchItem {
  section_id: string;
  document_id: string;
  document_title: string;
  document_short_title: string;
  provision_type: string;
  provision_number: string;
  heading: string | null;
  part_name: string | null;
  chapter_name: string | null;
  hierarchy_path: string;
  page_start: number;
  page_end: number;
  parse_status: string;
  match_excerpt: string;
  canonical_citation?: string | null;
}

export interface LibrarySearchResponse {
  query: string;
  total: number;
  limit: number;
  offset: number;
  items: LibrarySearchItem[];
}

export interface ClaimResponse {
  text: string;
  citation_ids: string[];
  supported?: boolean;
}

export interface CitationResponse {
  section_id: string;
  document_id: string;
  document_title: string;
  provision_number: string;
  heading: string | null;
  page_start: number;
  page_end: number;
  official_url: string;
  verification_status: string;
  excerpt: string | null;
  chunk_id?: string | null;
  canonical_citation?: string | null;
}

export interface EvidenceResponse {
  section_id: string;
  document_id: string;
  provision_number: string;
  heading: string | null;
  text: string;
  page_start: number;
  page_end: number;
  score: number;
  retrieval_method: string;
  chunk_id?: string | null;
  contributing_channels?: string[];
  fused_rank?: number | null;
  channel_ranks?: Record<string, number>;
  granularity?: string;
}

export interface ClosestSectionResponse {
  section_id: string;
  document_id: string;
  document_title: string;
  provision_type: string;
  provision_number: string;
  heading: string | null;
  page_start: number;
  page_end: number;
  match_channels: string[];
  suggestion_only: boolean;
  official_url: string;
  reason: string;
}

export interface ResearchResponse {
  answer_id: string;
  thread_id?: string | null;
  answerable: boolean;
  answer: string;
  claims: ClaimResponse[];
  citations: CitationResponse[];
  evidence: EvidenceResponse[];
  refusal_reason: string | null;
  refusal_message?: string | null;
  closest_sections?: ClosestSectionResponse[];
  retrieval: Record<string, unknown>;
  processing: Record<string, unknown>;
  created_at: string;
}

export interface RetrievalStatusResponse {
  chroma_available: boolean;
  collection_name: string;
  indexed_chunk_count: number;
  expected_chunk_count: number;
  index_in_sync: boolean;
  index_compatible: boolean;
  embedding_model: string;
  embedding_dimension: number | null;
  model_loaded: boolean;
  last_index_update: string | null;
  fts5_available: boolean;
  fts5_in_sync: boolean;
  degraded_mode: boolean;
  degraded_reasons: string[];
}

export interface ReindexResponse {
  status: string;
  collection_name: string;
  embedding_model: string;
  embedding_dimension: number | null;
  expected_chunks: number;
  indexed_chunks: number;
  upserted_chunks: number;
  deleted_stale_chunks: number;
  rebuilt: boolean;
  corpus_hash: string;
  elapsed_ms: number;
  warnings: string[];
  error: string | null;
}

export interface IngestionDocumentStatus {
  document_id: string;
  source_status: string;
  extraction_status: string;
  parsing_status: string;
  chunking_status: string;
  persistence_status: string;
  source_sha256: string | null;
  pages_processed: number | null;
  provisions_parsed: number | null;
  chunks_created: number | null;
  warnings: string[];
}

export interface IngestionStatusResponse {
  running: boolean;
  documents: IngestionDocumentStatus[];
  updated_at: string | null;
}

export interface IngestionRunResponse {
  status: string;
  started_at: string;
  completed_at: string;
  documents: IngestionDocumentStatus[];
}

export interface ThreadSummary {
  id: string;
  title: string;
  owner_user_id?: string | null;
  matter_id?: string | null;
  matter_name?: string | null;
  created_at: string;
  updated_at: string;
  answer_count: number;
  pin_count: number;
  latest_question?: string | null;
}

export interface ThreadListResponse {
  total: number;
  limit: number;
  offset: number;
  items: ThreadSummary[];
}

export interface ThreadAnswerResponse {
  id: string;
  thread_id?: string | null;
  question: string;
  answer: string;
  answerable: boolean;
  status: string;
  model_name?: string | null;
  refusal_reason?: string | null;
  claims: ClaimResponse[];
  citations: CitationResponse[];
  closest_sections: ClosestSectionResponse[];
  retrieval: Record<string, unknown>;
  created_at: string;
}

export interface ThreadPinResponse {
  id: string;
  thread_id: string;
  target_type: "answer" | "section";
  target_id: string;
  answer_id?: string | null;
  section_id?: string | null;
  title: string;
  document_id?: string | null;
  document_title?: string | null;
  provision_type?: string | null;
  provision_number?: string | null;
  canonical_citation?: string | null;
  page_start?: number | null;
  page_end?: number | null;
  official_url?: string | null;
  excerpt?: string | null;
  note?: string | null;
  suggestion_only: boolean;
  created_at: string;
}

export interface ThreadDetailResponse {
  id: string;
  title: string;
  owner_user_id?: string | null;
  matter_id?: string | null;
  matter_name?: string | null;
  created_at: string;
  updated_at: string;
  answer_count: number;
  answers: ThreadAnswerResponse[];
  pins: ThreadPinResponse[];
}

export interface EvaluationDatasetCase {
  id: string;
  category: string;
  difficulty: string;
  question: string;
  expected_answerable: boolean;
  expected_refusal_reason?: string | null;
}

export interface EvaluationDatasetResponse {
  dataset_id: string;
  dataset_version: string;
  dataset_sha256: string;
  total_questions: number;
  cases: EvaluationDatasetCase[];
}

export interface EvaluationRunSummary {
  run_id: string;
  dataset_id: string;
  dataset_version: string;
  dataset_sha256: string;
  corpus_hash: string;
  mode: "retrieval_only" | "full_answer" | "selected_cases";
  status: "completed" | "partial" | "failed";
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  skipped_cases: number;
  error_cases: number;
  report_path: string;
  started_at: string;
  completed_at: string;
  embedding_model?: string | null;
  gemini_model?: string | null;
  provider?: string | null;
  model_name?: string | null;
  triggered_by_user_id?: string | null;
  aggregate_metrics?: Record<string, unknown> | null;
}

export interface EvaluationCaseResult {
  case_id: string;
  category: string;
  difficulty: string;
  question: string;
  expected_answerable: boolean;
  actual_answerable: boolean | null;
  expected_refusal_reason: string | null;
  actual_refusal_reason: string | null;
  expected_primary_section_ids: string[];
  accepted_secondary_section_ids: string[];
  expected_closest_section_ids: string[];
  retrieved_evidence: Array<{
    section_id: string;
    chunk_id?: string | null;
    document_id: string;
    provision_number: string;
    heading?: string | null;
    page_start: number;
    page_end: number;
    rrf_score: number;
    fused_rank: number;
    contributing_channels: string[];
    channel_ranks: Record<string, number>;
  }>;
  retrieval_diagnostics: Record<string, unknown>;
  retrieval_metrics: {
    primary_recall_at_5: number;
    primary_recall_at_8: number;
    primary_hit_at_5: boolean;
    primary_hit_at_8: boolean;
    all_primary_retrieved_at_8: boolean;
    mrr: number;
    ndcg_at_5: number;
    primary_provisions_retrieved: string[];
    primary_provisions_missed: string[];
    secondary_provisions_retrieved: string[];
  } | null;
  actual_answer: string;
  verified_citations: CitationResponse[];
  rejected_citations: Array<{ section_id?: string; status?: string; reason?: string }>;
  claims: ClaimResponse[];
  closest_sections: ClosestSectionResponse[];
  citation_metrics: {
    valid_citation_count: number;
    invalid_citation_count: number;
    citation_existence_rate: number;
    primary_citation_precision: number;
    relevance_precision: number;
    primary_citation_recall: number;
    unsupported_claim_count: number;
    evaluated_for_answer_citations: boolean;
  } | null;
  execution_status: "completed" | "error" | "skipped";
  outcome: "passed" | "failed" | "error";
  error?: string | null;
  elapsed_ms: number;
}

export interface EvaluationRunDetail extends EvaluationRunSummary {
  app_commit_sha?: string | null;
  run_llm: boolean;
  retrieval_config: Record<string, unknown>;
  aggregate_metrics: Record<string, number | boolean | string | null>;
  warnings: string[];
  cases: EvaluationCaseResult[];
}

export interface EvaluationCompareResponse {
  baseline_run_id: string;
  candidate_run_id: string;
  comparable: boolean;
  warnings: string[];
  deltas: Record<string, number | null>;
}

export class ApiClientError extends Error {
  readonly code: string;
  readonly status: number | null;
  readonly isOffline: boolean;

  constructor(
    message: string,
    options: { code?: string; status?: number | null; isOffline?: boolean } = {},
  ) {
    super(message);
    this.name = "ApiClientError";
    this.code = options.code ?? "api_error";
    this.status = options.status ?? null;
    this.isOffline = options.isOffline ?? false;
  }
}

let inMemoryCsrfToken: string | null = null;

export function setCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token;
}

export function getCsrfToken(): string | null {
  return inMemoryCsrfToken;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

async function requestJson<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const controller = new AbortController();
  const timeoutMs = options.timeoutMs ?? 20_000;
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);

  const forwardAbort = () => controller.abort();
  options.signal?.addEventListener("abort", forwardAbort);

  const method = options.method ?? "GET";
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
  };
  if (method !== "GET" && inMemoryCsrfToken) {
    headers["X-CSRF-Token"] = inMemoryCsrfToken;
  }

  try {
    const init: RequestInit = {
      method,
      headers,
      credentials: "include",
      signal: controller.signal,
    };
    if (options.body !== undefined) {
      init.body = JSON.stringify(options.body);
    }

    const response = await fetch(`${API_BASE_URL}${path}`, init);

    const text = await response.text();
    let parsed: unknown = null;
    if (text) {
      try {
        parsed = JSON.parse(text);
      } catch {
        parsed = null;
      }
    }

    if (!response.ok) {
      const errObj =
        parsed && typeof parsed === "object" && "error" in parsed
          ? (parsed as { error?: { code?: string; message?: string } }).error
          : undefined;
      throw new ApiClientError(errObj?.message || `Backend request failed (${response.status})`, {
        code: errObj?.code || `http_${response.status}`,
        status: response.status,
        isOffline: false,
      });
    }

    if (response.status === 204 || !text) {
      return undefined as T;
    }

    return parsed as T;
  } catch (err) {
    if (err instanceof ApiClientError) {
      throw err;
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiClientError("Request timed out or was cancelled.", {
        code: "request_aborted",
        isOffline: false,
      });
    }
    throw new ApiClientError(
      "Python FastAPI backend is offline or unreachable at " + API_BASE_URL,
      {
        code: "backend_offline",
        isOffline: true,
      },
    );
  } finally {
    window.clearTimeout(timer);
    options.signal?.removeEventListener("abort", forwardAbort);
  }
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return requestJson<HealthResponse>(
    "/health",
    signal ? { signal, timeoutMs: 5_000 } : { timeoutMs: 5_000 },
  );
}

export function getDocuments(signal?: AbortSignal): Promise<DocumentResponse[]> {
  return requestJson<DocumentResponse[]>("/documents", signal ? { signal } : {});
}

export function getDocumentSections(
  documentId: string,
  params: { search?: string; provisionType?: string; limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<SectionListResponse> {
  const qs = new URLSearchParams();
  if (params.search?.trim()) qs.set("search", params.search.trim());
  if (params.provisionType) qs.set("provision_type", params.provisionType);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<SectionListResponse>(
    `/documents/${encodeURIComponent(documentId)}/sections${suffix}`,
    signal ? { signal } : {},
  );
}

export function getSectionDetail(sectionId: string, signal?: AbortSignal): Promise<SectionDetail> {
  return requestJson<SectionDetail>(
    `/sections/${encodeURIComponent(sectionId)}`,
    signal ? { signal } : {},
  );
}

export function searchLibraryProvisions(
  params: {
    q: string;
    documentId?: string;
    provisionType?: string;
    limit?: number;
    offset?: number;
  },
  signal?: AbortSignal,
): Promise<LibrarySearchResponse> {
  const qs = new URLSearchParams();
  qs.set("q", params.q.trim());
  if (params.documentId) qs.set("document_id", params.documentId);
  if (params.provisionType) qs.set("provision_type", params.provisionType);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  return requestJson<LibrarySearchResponse>(
    `/library/search?${qs.toString()}`,
    signal ? { signal } : {},
  );
}

export function askResearchQuestion(
  question: string,
  threadId: string | null = null,
  signal?: AbortSignal,
  matterId: string | null = null,
): Promise<ResearchResponse> {
  return requestJson<ResearchResponse>("/research/ask", {
    method: "POST",
    body: { question, thread_id: threadId, matter_id: matterId },
    ...(signal ? { signal } : {}),
    timeoutMs: 90_000,
  });
}

export function getIngestionStatus(signal?: AbortSignal): Promise<IngestionStatusResponse> {
  return requestJson<IngestionStatusResponse>("/ingestion/status", signal ? { signal } : {});
}

export function runIngestion(
  options: { documentIds?: string[]; force?: boolean } = {},
  signal?: AbortSignal,
): Promise<IngestionRunResponse> {
  return requestJson<IngestionRunResponse>("/ingestion/run", {
    method: "POST",
    body: {
      document_ids: options.documentIds ?? null,
      force: options.force ?? false,
    },
    ...(signal ? { signal } : {}),
    timeoutMs: 120_000,
  });
}

export function getRetrievalStatus(signal?: AbortSignal): Promise<RetrievalStatusResponse> {
  return requestJson<RetrievalStatusResponse>("/retrieval/status", signal ? { signal } : {});
}

export function triggerReindex(
  options: { forceRebuild?: boolean } = {},
  signal?: AbortSignal,
): Promise<ReindexResponse> {
  return requestJson<ReindexResponse>("/retrieval/reindex", {
    method: "POST",
    body: {
      force_rebuild: options.forceRebuild ?? false,
    },
    ...(signal ? { signal } : {}),
    timeoutMs: 120_000,
  });
}

export function getThreads(
  params: { limit?: number; offset?: number; matterId?: string } = {},
  signal?: AbortSignal,
): Promise<ThreadListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  if (params.matterId) qs.set("matter_id", params.matterId);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<ThreadListResponse>(`/threads${suffix}`, signal ? { signal } : {});
}

export function createThread(
  title: string,
  signal?: AbortSignal,
  matterId?: string | null,
): Promise<ThreadSummary> {
  return requestJson<ThreadSummary>("/threads", {
    method: "POST",
    body: { title, matter_id: matterId ?? null },
    ...(signal ? { signal } : {}),
  });
}

export function getThreadDetail(
  threadId: string,
  signal?: AbortSignal,
): Promise<ThreadDetailResponse> {
  return requestJson<ThreadDetailResponse>(
    `/threads/${encodeURIComponent(threadId)}`,
    signal ? { signal } : {},
  );
}

export function renameThread(
  threadId: string,
  title: string,
  signal?: AbortSignal,
): Promise<ThreadSummary> {
  return requestJson<ThreadSummary>(`/threads/${encodeURIComponent(threadId)}`, {
    method: "PATCH",
    body: { title },
    ...(signal ? { signal } : {}),
  });
}

export function getThreadPins(
  threadId: string,
  signal?: AbortSignal,
): Promise<ThreadPinResponse[]> {
  return requestJson<ThreadPinResponse[]>(
    `/threads/${encodeURIComponent(threadId)}/pins`,
    signal ? { signal } : {},
  );
}

export function pinThreadItem(
  threadId: string,
  payload: {
    target_type: "answer" | "section";
    answer_id?: string | null;
    section_id?: string | null;
    note?: string | null;
    suggestion_only?: boolean;
  },
  signal?: AbortSignal,
): Promise<ThreadPinResponse> {
  return requestJson<ThreadPinResponse>(`/threads/${encodeURIComponent(threadId)}/pins`, {
    method: "POST",
    body: payload,
    ...(signal ? { signal } : {}),
  });
}

export function unpinThreadItem(
  threadId: string,
  pinId: string,
  signal?: AbortSignal,
): Promise<void> {
  return requestJson<void>(
    `/threads/${encodeURIComponent(threadId)}/pins/${encodeURIComponent(pinId)}`,
    {
      method: "DELETE",
      ...(signal ? { signal } : {}),
    },
  );
}

export function getEvaluationDataset(signal?: AbortSignal): Promise<EvaluationDatasetResponse> {
  return requestJson<EvaluationDatasetResponse>("/evaluation/dataset", signal ? { signal } : {});
}

export function listEvaluationRuns(
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<{ runs: EvaluationRunSummary[] }> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<{ runs: EvaluationRunSummary[] }>(
    `/evaluation/runs${suffix}`,
    signal ? { signal } : {},
  );
}

export function startEvaluationRun(
  payload: {
    mode: "retrieval_only" | "full_answer" | "selected_cases";
    caseIds?: string[] | null;
    includeLlm?: boolean;
    enableSemantic?: boolean;
  },
  signal?: AbortSignal,
): Promise<EvaluationRunDetail> {
  return requestJson<EvaluationRunDetail>("/evaluation/run", {
    method: "POST",
    body: {
      mode: payload.mode,
      case_ids: payload.caseIds ?? null,
      include_llm: payload.includeLlm ?? false,
      enable_semantic: payload.enableSemantic ?? true,
    },
    ...(signal ? { signal } : {}),
    timeoutMs: 300_000,
  });
}

export function getEvaluationRun(
  runId: string,
  signal?: AbortSignal,
): Promise<EvaluationRunDetail> {
  return requestJson<EvaluationRunDetail>(
    `/evaluation/runs/${encodeURIComponent(runId)}`,
    signal ? { signal } : {},
  );
}

export function compareEvaluationRuns(
  baselineRunId: string,
  candidateRunId: string,
  signal?: AbortSignal,
): Promise<EvaluationCompareResponse> {
  const qs = new URLSearchParams({
    baseline_run_id: baselineRunId,
    candidate_run_id: candidateRunId,
  });
  return requestJson<EvaluationCompareResponse>(
    `/evaluation/compare?${qs.toString()}`,
    signal ? { signal } : {},
  );
}

export function getEvaluationExportUrl(runId: string, format: "json" | "csv"): string {
  return `${API_BASE_URL}/evaluation/runs/${encodeURIComponent(runId)}/export?format=${format}`;
}

export function getAuthStatus(signal?: AbortSignal): Promise<AuthStatusResponse> {
  return requestJson<AuthStatusResponse>("/auth/status", signal ? { signal } : {});
}

export async function setupAdministrator(payload: {
  username: string;
  email: string;
  full_name: string;
  password: string;
}): Promise<AuthSession> {
  const session = await requestJson<AuthSession>("/auth/setup", {
    method: "POST",
    body: payload,
  });
  setCsrfToken(session.csrf_token);
  return session;
}

export async function loginUser(payload: {
  identifier: string;
  password: string;
}): Promise<AuthSession> {
  const session = await requestJson<AuthSession>("/auth/login", {
    method: "POST",
    body: payload,
  });
  setCsrfToken(session.csrf_token);
  return session;
}

export async function loginDemoReviewer(): Promise<AuthSession> {
  const session = await requestJson<AuthSession>("/auth/demo-login", {
    method: "POST",
  });
  setCsrfToken(session.csrf_token);
  return session;
}

export async function getCurrentSession(signal?: AbortSignal): Promise<AuthSession> {
  const session = await requestJson<AuthSession>("/auth/me", signal ? { signal } : {});
  setCsrfToken(session.csrf_token);
  return session;
}

export async function logoutUser(): Promise<void> {
  try {
    await requestJson<void>("/auth/logout", { method: "POST" });
  } finally {
    setCsrfToken(null);
  }
}

export function changePassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<void> {
  return requestJson<void>("/auth/change-password", {
    method: "POST",
    body: payload,
  });
}

export function listUsers(signal?: AbortSignal): Promise<AuthUser[]> {
  return requestJson<AuthUser[]>("/auth/users", signal ? { signal } : {});
}

export function createUserAccount(payload: {
  username: string;
  email: string;
  full_name: string;
  password: string;
  role: "administrator" | "associate";
}): Promise<AuthUser> {
  return requestJson<AuthUser>("/auth/users", {
    method: "POST",
    body: payload,
  });
}

export function updateUserAccount(
  userId: string,
  payload: { is_active?: boolean; role?: "administrator" | "associate" },
): Promise<AuthUser> {
  return requestJson<AuthUser>(`/auth/users/${encodeURIComponent(userId)}`, {
    method: "PATCH",
    body: payload,
  });
}

export function listMatters(signal?: AbortSignal): Promise<MatterSummary[]> {
  return requestJson<MatterSummary[]>("/matters", signal ? { signal } : {});
}

export function createMatter(payload: {
  name: string;
  reference_code?: string | null;
  description?: string | null;
}): Promise<MatterSummary> {
  return requestJson<MatterSummary>("/matters", {
    method: "POST",
    body: payload,
  });
}

export function getMatter(matterId: string, signal?: AbortSignal): Promise<MatterSummary> {
  return requestJson<MatterSummary>(
    `/matters/${encodeURIComponent(matterId)}`,
    signal ? { signal } : {},
  );
}

export function getMatterThreads(
  matterId: string,
  signal?: AbortSignal,
): Promise<ThreadListResponse> {
  return requestJson<ThreadListResponse>(
    `/matters/${encodeURIComponent(matterId)}/threads`,
    signal ? { signal } : {},
  );
}

export async function uploadDocumentFile(formData: FormData): Promise<DocumentResponse> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (inMemoryCsrfToken) {
    headers["X-CSRF-Token"] = inMemoryCsrfToken;
  }
  const response = await fetch(`${API_BASE_URL}/documents/upload`, {
    method: "POST",
    headers,
    body: formData,
    credentials: "include",
  });
  const text = await response.text();
  const parsed = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const errObj =
      parsed && typeof parsed === "object" && "error" in parsed
        ? (parsed as { error?: { code?: string; message?: string } }).error
        : undefined;
    throw new ApiClientError(errObj?.message || `Document upload failed (${response.status})`, {
      code: errObj?.code || `http_${response.status}`,
      status: response.status,
      isOffline: false,
    });
  }
  return parsed as DocumentResponse;
}

export function importDocumentFromUrl(payload: {
  url: string;
  title: string;
  document_type: string;
  year: number;
  jurisdiction: string;
  issuing_authority: string;
  visibility?: string;
}): Promise<DocumentResponse> {
  return requestJson<DocumentResponse>("/documents/import-url", {
    method: "POST",
    body: payload,
    timeoutMs: 90_000,
  });
}

export function retryCustomDocumentIngestion(documentId: string): Promise<DocumentResponse> {
  return requestJson<DocumentResponse>(`/documents/${encodeURIComponent(documentId)}/retry`, {
    method: "POST",
    timeoutMs: 90_000,
  });
}

export function getLlmSettings(signal?: AbortSignal): Promise<LlmSettingsResponse> {
  return requestJson<LlmSettingsResponse>("/settings/llm", signal ? { signal } : {});
}

export function getUsageSummary(
  params: { matterId?: string; limit?: number } = {},
  signal?: AbortSignal,
): Promise<UsageSummaryResponse> {
  const qs = new URLSearchParams();
  if (params.matterId) qs.set("matter_id", params.matterId);
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<UsageSummaryResponse>(`/usage${suffix}`, signal ? { signal } : {});
}
