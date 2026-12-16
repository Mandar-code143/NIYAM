from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database.models import Section


@dataclass(frozen=True)
class CitationCandidate:
    section_id: str
    document_id: str | None = None
    provision_number: str | None = None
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
    page_start: int
    page_end: int
    official_url: str
    verification_status: str
    is_valid: bool
    excerpt: str | None = None
    rejection_reason: str | None = None


def verify_citations(
    session: Session,
    candidates: list[CitationCandidate],
    retrieved_section_ids: set[str],
) -> list[VerifiedCitationResult]:
    """Verify citation candidates against the database and retrieved evidence context."""
    results: list[VerifiedCitationResult] = []
    seen_section_ids: set[str] = set()

    for candidate in candidates:
        sec_id = candidate.section_id.strip()
        if not sec_id:
            results.append(
                VerifiedCitationResult(
                    section_id="",
                    document_id=candidate.document_id,
                    document_title=None,
                    provision_number=candidate.provision_number,
                    heading=None,
                    page_start=candidate.page_start or 0,
                    page_end=candidate.page_end or 0,
                    official_url="",
                    verification_status="invalid_identifier",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Empty section_id",
                )
            )
            continue

        # Deduplicate repeated citations to the same section
        if sec_id in seen_section_ids:
            continue
        seen_section_ids.add(sec_id)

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
                    page_start=candidate.page_start or 0,
                    page_end=candidate.page_end or 0,
                    official_url="",
                    verification_status="missing_source",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason=f"Section '{sec_id}' does not exist in the corpus database",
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
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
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
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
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

        if sec_id not in retrieved_section_ids:
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
                    verification_status="not_in_retrieved_context",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Section was not present in the retrieved evidence context for this answer",
                )
            )
            continue

        if (
            (candidate.page_start is not None and candidate.page_start != section.page_start)
            or (candidate.page_end is not None and candidate.page_end != section.page_end)
            or section.page_start <= 0
            or section.page_end < section.page_start
        ):
            results.append(
                VerifiedCitationResult(
                    section_id=sec_id,
                    document_id=section.document_id,
                    document_title=section.document.title,
                    provision_number=section.provision_number,
                    heading=section.heading,
                    page_start=section.page_start,
                    page_end=section.page_end,
                    official_url=section.document.official_url,
                    verification_status="invalid_page_range",
                    is_valid=False,
                    excerpt=candidate.excerpt,
                    rejection_reason="Page range does not match stored statutory section",
                )
            )
            continue

        excerpt = candidate.excerpt or (section.full_text[:320].strip() + ("..." if len(section.full_text) > 320 else ""))
        results.append(
            VerifiedCitationResult(
                section_id=sec_id,
                document_id=section.document_id,
                document_title=section.document.title,
                provision_number=section.provision_number,
                heading=section.heading,
                page_start=section.page_start,
                page_end=section.page_end,
                official_url=section.document.official_url,
                verification_status="verified_source_reference",
                is_valid=True,
                excerpt=excerpt,
            )
        )

    return results
