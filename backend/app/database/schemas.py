from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    database_connected: bool
    document_count: int
    section_count: int
    chunk_count: int
    gemini_configured: bool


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
    created_at: datetime
    updated_at: datetime


class SectionSummary(BaseModel):
    id: str
    document_id: str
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


class SectionDetail(SectionSummary):
    full_text: str
    warnings: list[str] = Field(default_factory=list)
    document_title: str
    official_url: str
    source_sha256: str | None
    source_version: str | None


class SectionListResponse(BaseModel):
    document_id: str
    total: int
    limit: int
    offset: int
    items: list[SectionSummary] = Field(default_factory=list)


class ResearchAsk(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    thread_id: str | None = None


class ClaimResponse(BaseModel):
    text: str
    citation_ids: list[str]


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


class ResearchResponse(BaseModel):
    answer_id: str
    answerable: bool
    answer: str
    claims: list[ClaimResponse] = Field(default_factory=list)
    citations: list[CitationResponse] = Field(default_factory=list)
    evidence: list[EvidenceResponse] = Field(default_factory=list)
    refusal_reason: str | None = None
    retrieval: dict[str, object]
    processing: dict[str, object]
    created_at: datetime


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


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, object] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
