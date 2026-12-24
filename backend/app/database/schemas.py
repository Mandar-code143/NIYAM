from __future__ import annotations

from typing import Literal
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    database_connected: bool
    document_count: int
    section_count: int
    chunk_count: int
    gemini_configured: bool
    llm_configured: bool = False
    llm_provider: str = "gemini"
    auth_initialized: bool = False
    app_version: str = "1.0.2"


class DocumentResponse(BaseModel):
    id: str
    title: str
    short_title: str
    document_type: str
    jurisdiction: str
    year: int
    issuing_authority: str
    official_url: str
    source_file_path: str | None
    source_sha256: str | None
    source_version: str | None
    ingestion_status: str
    extraction_status: str
    provision_count: int
    extracted_page_count: int
    page_count: int | None
    warnings: list[str] = Field(default_factory=list)
    is_custom_upload: bool = False
    visibility: str = "corpus"
    uploaded_by_user_id: str | None = None
    source_format: str = "pdf"
    created_at: datetime
    updated_at: datetime


class SectionSummary(BaseModel):
    id: str
    document_id: str
    parent_section_id: str | None = None
    provision_type: str
    provision_number: str
    heading: str | None
    part_name: str | None
    chapter_name: str | None
    hierarchy_path: str
    page_start: int
    page_end: int
    parse_status: str
    parse_confidence: float


class LibrarySearchItem(BaseModel):
    section_id: str
    document_id: str
    document_title: str
    document_short_title: str
    provision_type: str
    provision_number: str
    heading: str | None
    part_name: str | None
    chapter_name: str | None
    hierarchy_path: str
    page_start: int
    page_end: int
    parse_status: str
    match_excerpt: str
    canonical_citation: str | None = None


class LibrarySearchResponse(BaseModel):
    query: str
    total: int
    limit: int
    offset: int
    items: list[LibrarySearchItem] = Field(default_factory=list)


class LegalStatusSummary(BaseModel):
    status: str = "unverified"
    effective_from: str | None = None
    effective_to: str | None = None
    notification_source_id: str | None = None
    verified_at: datetime | None = None


class SectionDetail(SectionSummary):
    full_text: str
    warnings: list[str] = Field(default_factory=list)
    document_title: str
    official_url: str
    source_sha256: str | None
    source_version: str | None
    canonical_citation: str | None = None
    legal_status: LegalStatusSummary | None = None


class SectionListResponse(BaseModel):
    document_id: str
    total: int
    limit: int
    offset: int
    items: list[SectionSummary] = Field(default_factory=list)


class ResearchAsk(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None
    matter_id: str | None = None


class ClaimResponse(BaseModel):
    text: str
    citation_ids: list[str]
    supported: bool = True


class CitationResponse(BaseModel):
    section_id: str
    document_id: str
    document_title: str
    provision_number: str
    heading: str | None
    page_start: int
    page_end: int
    official_url: str
    verification_status: str
    excerpt: str | None = None
    chunk_id: str | None = None
    canonical_citation: str | None = None


class EvidenceResponse(BaseModel):
    section_id: str
    document_id: str
    provision_number: str
    heading: str | None
    text: str
    page_start: int
    page_end: int
    score: float
    retrieval_method: str
    chunk_id: str | None = None
    contributing_channels: list[str] = Field(default_factory=list)
    fused_rank: int | None = None
    channel_ranks: dict[str, int] = Field(default_factory=dict)
    granularity: str = "chunk"


class ClosestSectionResponse(BaseModel):
    section_id: str
    document_id: str
    document_title: str
    provision_type: str
    provision_number: str
    heading: str | None
    page_start: int
    page_end: int
    match_channels: list[str] = Field(default_factory=list)
    suggestion_only: bool = True
    official_url: str
    reason: str = ""


class ResearchResponse(BaseModel):
    answer_id: str
    thread_id: str | None = None
    answerable: bool
    answer: str
    claims: list[ClaimResponse] = Field(default_factory=list)
    citations: list[CitationResponse] = Field(default_factory=list)
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    refusal_reason: str | None = None
    refusal_message: str | None = None
    closest_sections: list[ClosestSectionResponse] = Field(default_factory=list)
    retrieval: dict[str, object]
    processing: dict[str, object]
    created_at: datetime


class RetrievalStatusResponse(BaseModel):
    chroma_available: bool
    collection_name: str
    indexed_chunk_count: int
    expected_chunk_count: int
    index_in_sync: bool
    index_compatible: bool
    embedding_model: str
    embedding_dimension: int | None
    model_loaded: bool
    last_index_update: str | None
    fts5_available: bool
    fts5_in_sync: bool
    degraded_mode: bool
    degraded_reasons: list[str] = Field(default_factory=list)


class ReindexRequest(BaseModel):
    force_rebuild: bool = False


class ReindexResponse(BaseModel):
    status: str
    collection_name: str
    embedding_model: str
    embedding_dimension: int | None
    expected_chunks: int
    indexed_chunks: int
    upserted_chunks: int
    deleted_stale_chunks: int
    rebuilt: bool
    corpus_hash: str
    elapsed_ms: float
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class IngestionDocumentStatus(BaseModel):
    document_id: str
    source_status: str
    extraction_status: str
    parsing_status: str
    chunking_status: str
    persistence_status: str
    source_sha256: str | None = None
    pages_processed: int | None = None
    provisions_parsed: int | None = None
    chunks_created: int | None = None
    warnings: list[str] = Field(default_factory=list)


class IngestionStatusResponse(BaseModel):
    running: bool
    documents: list[IngestionDocumentStatus]
    updated_at: datetime | None = None


class IngestionRunRequest(BaseModel):
    document_ids: list[str] | None = None
    force: bool = False


class IngestionRunResponse(BaseModel):
    status: str
    started_at: datetime
    completed_at: datetime
    documents: list[IngestionDocumentStatus]


class ThreadCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    matter_id: str | None = None


class ThreadRename(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ThreadSummary(BaseModel):
    id: str
    title: str
    owner_user_id: str | None = None
    matter_id: str | None = None
    matter_name: str | None = None
    created_at: datetime
    updated_at: datetime
    answer_count: int
    pin_count: int = 0
    latest_question: str | None = None


class ThreadListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ThreadSummary] = Field(default_factory=list)


class ThreadAnswerResponse(BaseModel):
    id: str
    thread_id: str | None = None
    question: str
    answer: str
    answerable: bool
    status: str
    model_name: str | None = None
    refusal_reason: str | None = None
    claims: list[ClaimResponse] = Field(default_factory=list)
    citations: list[CitationResponse] = Field(default_factory=list)
    closest_sections: list[ClosestSectionResponse] = Field(default_factory=list)
    retrieval: dict[str, object] = Field(default_factory=dict)
    created_at: datetime


class ThreadPinCreate(BaseModel):
    target_type: Literal["answer", "section"]
    answer_id: str | None = None
    section_id: str | None = None
    note: str | None = Field(default=None, max_length=500)
    suggestion_only: bool = False


class ThreadPinResponse(BaseModel):
    id: str
    thread_id: str
    target_type: str
    target_id: str
    answer_id: str | None = None
    section_id: str | None = None
    title: str
    document_id: str | None = None
    document_title: str | None = None
    provision_type: str | None = None
    provision_number: str | None = None
    canonical_citation: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    official_url: str | None = None
    excerpt: str | None = None
    note: str | None = None
    suggestion_only: bool = False
    created_at: datetime


class ThreadDetailResponse(BaseModel):
    id: str
    title: str
    owner_user_id: str | None = None
    matter_id: str | None = None
    matter_name: str | None = None
    created_at: datetime
    updated_at: datetime
    answer_count: int
    answers: list[ThreadAnswerResponse] = Field(default_factory=list)
    pins: list[ThreadPinResponse] = Field(default_factory=list)


class EvaluationRunRequest(BaseModel):
    mode: Literal["retrieval_only", "full_answer", "selected_cases"] = "retrieval_only"
    case_ids: list[str] | None = None
    include_llm: bool = False
    enable_semantic: bool = True


class EvaluationRunSummary(BaseModel):
    run_id: str
    dataset_id: str
    dataset_version: str
    dataset_sha256: str
    corpus_hash: str
    mode: str
    status: str
    total_cases: int
    passed_cases: int
    failed_cases: int
    skipped_cases: int
    error_cases: int
    report_path: str
    started_at: str
    completed_at: str
    embedding_model: str | None = None
    gemini_model: str | None = None
    provider: str | None = None
    model_name: str | None = None
    triggered_by_user_id: str | None = None
    aggregate_metrics: dict[str, object] | None = None


class EvaluationRunListResponse(BaseModel):
    runs: list[EvaluationRunSummary] = Field(default_factory=list)


class EvaluationCompareResponse(BaseModel):
    baseline_run_id: str
    candidate_run_id: str
    comparable: bool
    warnings: list[str] = Field(default_factory=list)
    deltas: dict[str, float | None] = Field(default_factory=dict)


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, object] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class AuthStatusResponse(BaseModel):
    setup_required: bool
    demo_mode: bool = False
    app_version: str = "1.0.2"


class AdminSetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: str = Field(min_length=3, max_length=200)
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=10, max_length=128)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=128)


class AuthUserResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: str
    role: Literal["administrator", "associate"]
    is_active: bool
    is_demo: bool = False
    created_at: datetime
    last_login_at: datetime | None = None


class AuthSessionResponse(BaseModel):
    user: AuthUserResponse
    csrf_token: str
    expires_at: datetime


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class AdminCreateUserRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    email: str = Field(min_length=3, max_length=200)
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    role: Literal["administrator", "associate"] = "associate"


class AdminUpdateUserRequest(BaseModel):
    is_active: bool | None = None
    role: Literal["administrator", "associate"] | None = None


class MatterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=240)
    reference_code: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)


class MatterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=240)
    reference_code: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)


class MatterMemberAdd(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    role: Literal["owner", "contributor", "viewer"] = "contributor"


class MatterSummary(BaseModel):
    id: str
    name: str
    reference_code: str | None = None
    description: str | None = None
    owner_user_id: str
    thread_count: int = 0
    created_at: datetime
    updated_at: datetime


class MatterMemberResponse(BaseModel):
    user_id: str
    username: str
    full_name: str
    email: str
    role: str


class LlmSettingsResponse(BaseModel):
    provider: str
    model: str
    base_url: str | None = None
    timeout_seconds: float
    configured: bool
    masked_api_key: str | None = None
    config_valid: bool
    config_error: str | None = None
    supported_providers: list[str] = Field(default_factory=lambda: ["gemini", "openai_compatible", "local_openai"])
