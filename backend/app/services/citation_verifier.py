from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import Chunk, Section
from app.services.citation_formatter import format_verified_citation


@dataclass(frozen=True)
class CitationCandidate:
    section_id: str
    document_id: str | None = None
    provision_number: str | None = None
    chunk_id: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    excerpt: str | None = None


@dataclass(frozen=True)
class VerifiedCitationResult:
    section_id: str
    document_id: str | None
    document_title: str | None
    provision_number: str | None
    heading: str | None
    chunk_id: str | None
    page_start: int
    page_end: int
    official_url: str
    canonical_citation: str | None
    verification_status: str
    is_valid: bool
    excerpt: str | None = None
    rejection_reason: str | None = None


@dataclass(frozen=True)
class ClaimVerificationResult:
    text: str
    citation_ids: list[str]
    supported: bool
    rejected_citation_ids: list[str]


def verify_citations(
    session: Session,
    candidates: list[CitationCandidate],
    retrieved_section_ids: set[str],
    retrieved_chunk_ids: set[str] | None = None,
) -> list[VerifiedCitationResult]:
    """Verify citation candidates against SQLite Section/Document/Chunk truth and retrieved context."""
    results: list[VerifiedCitationResult] = []
    seen_keys: set[tuple[str, str | None]] = set()

    for candidate in candidates:
        sec_id = candidate.section_id.strip()
        chunk_id = candidate.chunk_id.strip() if candidate.chunk_id else None

        if not sec_id:
            results.append(
                VerifiedCitationResult(
                    section_id="",
                    document_id=candidate.document_id,
                    document_title=None,
                    provision_number=candidate.provision_number,
                    heading=None,
                    chunk_id=chunk_id,
                    page_start=candidate.page_start or 0,
                    page_end=candidate.page_end or 0,
                    official_url="",
                    canonical_citation=None,
                    verification_status="invalid_identifier",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Empty section_id",
                )
            )
            continue

        dedupe_key = (sec_id, None)  # Deduplicate by section_id for clean citation output
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)

        section = session.scalar(
            select(Section).options(joinedload(Section.document)).where(Section.id == sec_id)
        )
        if section is None or section.document is None:
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=candidate.document_id,
                    document_title=None,
                    provision_number=candidate.provision_number,
                    heading=None,
                    chunk_id=chunk_id,
                    page_start=candidate.page_start or 0,
                    page_end=candidate.page_end or 0,
                    official_url="",
                    canonical_citation=None,
                    verification_status="missing_source",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason=f"Section '{sec_id}' does not exist in the corpus database",
                )
            )
            continue

        if section.parse_status == "failed" or not section.document.official_url:
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    chunk_id=chunk_id,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url or "",
                    canonical_citation=None,
                    verification_status="source_not_available",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Section source is marked failed or missing official source metadata",
                )
            )
            continue

        if candidate.document_id is not None and candidate.document_id != section.document_id:
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    chunk_id=chunk_id,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
                    canonical_citation=None,
                    verification_status="invalid_identifier",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason=(
                        f"Document ID mismatch: expected '{section.document_id}', got '{candidate.document_id}'"
                    ),
                )
            )
            continue

        if (
            candidate.provision_number is not None
            and candidate.provision_number.strip().upper() != section.provision_number.strip().upper()
        ):
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    chunk_id=chunk_id,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
                    canonical_citation=None,
                    verification_status="invalid_identifier",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason=(
                        f"Provision number mismatch: expected '{section.provision_number}', "
                        f"got '{candidate.provision_number}'"
                    ),
                )
            )
            continue

        # Optional chunk integrity verification
        chunk_obj: Chunk | None = None
        if chunk_id is not None:
            chunk_obj = session.get(Chunk, chunk_id)
            if chunk_obj is None:
                results.append(
                    VerifiedCitationResult(
                        section_id=sec_id,
                        document_id=section.document_id,
                        document_title=section.document.title,
                        provision_number=section.provision_number,
                        heading=section.heading,
                        chunk_id=chunk_id,
                        page_start=section.page_start,
                        page_end=section.page_end,
                        official_url=section.document.official_url,
                        canonical_citation=None,
                        verification_status="chunk_section_mismatch",
                        is_valid=False,
                        excerpt=candidate.excerpt,
                        rejection_reason=f"Chunk '{chunk_id}' does not exist in SQLite",
                    )
                )
                continue
            if chunk_obj.section_id != section.id:
                results.append(
                    VerifiedCitationResult(
                        section_id=sec_id,
                        document_id=section.document_id,
                        document_title=section.document.title,
                        provision_number=section.provision_number,
                        heading=section.heading,
                        chunk_id=chunk_id,
                        page_start=section.page_start,
                        page_end=section.page_end,
                        official_url=section.document.official_url,
                        canonical_citation=None,
                        verification_status="chunk_section_mismatch",
                        is_valid=False,
                        excerpt=candidate.excerpt,
                        rejection_reason=f"Chunk '{chunk_id}' belongs to '{chunk_obj.section_id}', not '{section.id}'",
                    )
                )
                continue
            if chunk_obj.document_id != section.document_id:
                results.append(
                    VerifiedCitationResult(
                        section_id=sec_id,
                        document_id=section.document_id,
                        document_title=section.document.title,
                        provision_number=section.provision_number,
                        heading=section.heading,
                        chunk_id=chunk_id,
                        page_start=section.page_start,
                        page_end=section.page_end,
                        official_url=section.document.official_url,
                        canonical_citation=None,
                        verification_status="document_mismatch",
                        is_valid=False,
                        excerpt=candidate.excerpt,
                        rejection_reason=f"Chunk document mismatch for '{chunk_id}'",
                    )
                )
                continue
            if retrieved_chunk_ids is not None and chunk_id not in retrieved_chunk_ids:
                results.append(
                    VerifiedCitationResult(
                        section_id=sec_id,
                        document_id=section.document_id,
                        document_title=section.document.title,
                        provision_number=section.provision_number,
                        heading=section.heading,
                        chunk_id=chunk_id,
                        page_start=chunk_obj.page_start,
                        page_end=chunk_obj.page_end,
                        official_url=section.document.official_url,
                        canonical_citation=None,
                        verification_status="not_in_retrieved_context",
                        is_valid=False,
                        excerpt=candidate.excerpt,
                        rejection_reason=f"Chunk '{chunk_id}' was not in retrieved evidence context",
                    )
                )
                continue

        if sec_id not in retrieved_section_ids:
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    chunk_id=chunk_id,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
                    canonical_citation=None,
                    verification_status="not_in_retrieved_context",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Section was not present in the retrieved evidence context for this answer",
                )
            )
            continue

        expected_p_start = chunk_obj.page_start if chunk_obj is not None else section.page_start
        expected_p_end = chunk_obj.page_end if chunk_obj is not None else section.page_end

        if (
            (candidate.page_start is not None and candidate.page_start != expected_p_start)
            or (candidate.page_end is not None and candidate.page_end != expected_p_end)
            or expected_p_start <= 0
            or expected_p_end < expected_p_start
        ):
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document_title if hasattr(section, "document_title") else section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    chunk_id=chunk_id,
                    page_start=expected_p_start,
                    page_end=expected_p_end,
                    official_url=section.document.official_url,
                    canonical_citation=None,
                    verification_status="invalid_page_range",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Page range does not match stored statutory section/chunk",
                )
            )
            continue

        canonical = format_verified_citation(section, chunk=chunk_obj)
        source_text = chunk_obj.text if chunk_obj is not None else section.full_text
        excerpt = candidate.excerpt or (source_text[:320].strip() + ("..." if len(source_text) > 320 else ""))

        results.append(
            VerifiedCitationResult(
                section_id=sec_id,
                document_id=section.document_id,
                document_title=section.document.title,
                provision_number=section.provision_number,
                heading=section.heading,
                chunk_id=chunk_id,
                page_start=expected_p_start,
                page_end=expected_p_end,
                official_url=section.document.official_url,
                canonical_citation=canonical,
                verification_status="verified_source_reference",
                is_valid=True,
                excerpt=excerpt,
            )
        )

    return results


def verify_claims_support(
    claims: list[tuple[str, list[str]]],
    valid_section_ids: set[str],
) -> list[ClaimVerificationResult]:
    """Verify each claim links to >=1 verified retrieved source reference.

    Note: This validates citation existence and retrieval-context linkage only, not independent
    semantic legal entailment. Human legal verification remains required.
    """
    verified: list[ClaimVerificationResult] = []
    for claim_text, raw_ids in claims:
        kept = [cid for cid in dict.fromkeys(raw_ids) if cid in valid_section_ids]
        rejected = [cid for cid in dict.fromkeys(raw_ids) if cid not in valid_section_ids]
        verified.append(
            ClaimVerificationResult(
                text=claim_text,
                citation_ids=kept,
                supported=len(kept) > 0,
                rejected_citation_ids=rejected,
            )
        )
    return verified
