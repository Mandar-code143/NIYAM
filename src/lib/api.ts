export const API_BASE_URL =
  import.meta.env["VITE_API_BASE_URL"]?.replace(/\/+$/, "") || "http://localhost:8000/api";

export interface HealthResponse {
  status: string;
  database_connected: boolean;
  document_count: number;
  section_count: number;
  chunk_count: number;
  gemini_configured: boolean;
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
  created_at: string;
  updated_at: string;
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
  created_at: string;
  updated_at: string;
  answer_count: number;
  answers: ThreadAnswerResponse[];
  pins: ThreadPinResponse[];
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

  try {
    const init: RequestInit = {
      method: options.method ?? "GET",
      headers: {
        Accept: "application/json",
        ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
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
): Promise<ResearchResponse> {
  return requestJson<ResearchResponse>("/research/ask", {
    method: "POST",
    body: { question, thread_id: threadId },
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
  params: { limit?: number; offset?: number } = {},
  signal?: AbortSignal,
): Promise<ThreadListResponse> {
  const qs = new URLSearchParams();
  if (params.limit !== undefined) qs.set("limit", String(params.limit));
  if (params.offset !== undefined) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<ThreadListResponse>(`/threads${suffix}`, signal ? { signal } : {});
}

export function createThread(title: string, signal?: AbortSignal): Promise<ThreadSummary> {
  return requestJson<ThreadSummary>("/threads", {
    method: "POST",
    body: { title },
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
