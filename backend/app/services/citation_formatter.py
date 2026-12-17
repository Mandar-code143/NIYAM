from __future__ import annotations

from dataclasses import dataclass

from app.database.models import Chunk, Document, Section


@dataclass(frozen=True)
class CitationDisplayData:
    section_id: str
    document_id: str
    document_title: str
    document_short_title: str
    provision_label: str
    page_label: str
    canonical_citation: str
    official_url: str


def _format_provision_label(provision_type: str, provision_number: str) -> str:
    ptype = (provision_type or "").strip().lower()
    pnum = (provision_number or "").strip()
    if ptype == "section":
        return f"Section {pnum}"
    if ptype == "rule":
        return f"Rule {pnum}"
    if ptype == "schedule":
        return pnum
    return f"{ptype.capitalize()} {pnum}".strip()


def _format_page_label(page_start: int, page_end: int) -> str:
    if page_start <= 0 or page_end < page_start:
        return "PDF p. unknown"
    if page_start == page_end:
        return f"PDF p. {page_start}"
    return f"PDF pp. {page_start}–{page_end}"


def validate_citation_display_data(section: Section, chunk: Chunk | None = None) -> tuple[bool, str | None]:
    """Validate database integrity before constructing canonical citation display metadata."""
    if not section or not section.id:
        return False, "Missing statutory section record"
    doc: Document | None = section.document
    if doc is None or not doc.title or not doc.official_url:
        return False, f"Missing source document metadata for '{section.id}'"
    if section.parse_status == "failed":
        return False, f"Section '{section.id}' has failed parse status"

    p_start = chunk.page_start if chunk is not None else section.page_start
    p_end = chunk.page_end if chunk is not None else section.page_end
    if p_start <= 0 or p_end < p_start:
        return False, f"Invalid page span ({p_start}..{p_end}) for '{section.id}'"
    return True, None


def build_citation_label(section: Section, chunk: Chunk | None = None) -> CitationDisplayData:
    """Build verified canonical citation metadata strictly from authoritative SQLite records."""
    ok, err = validate_citation_display_data(section, chunk=chunk)
    if not ok:
        raise ValueError(err or "Invalid citation metadata")

    doc = section.document
    short_title = (doc.short_title or doc.title).strip()
    prov_label = _format_provision_label(section.provision_type, section.provision_number)
    p_start = chunk.page_start if chunk is not None else section.page_start
    p_end = chunk.page_end if chunk is not None else section.page_end
    page_label = _format_page_label(p_start, p_end)
    canonical = f"[{short_title}, {prov_label}, {page_label}]"

    return CitationDisplayData(
        section_id=section.id,
        document_id=doc.id,
        document_title=doc.title,
        document_short_title=short_title,
        provision_label=prov_label,
        page_label=page_label,
        canonical_citation=canonical,
        official_url=doc.official_url,
    )


def format_verified_citation(section: Section, chunk: Chunk | None = None) -> str:
    """Return canonical citation string: '[Document Short Title, Section/Rule X, PDF pp. Y–Z]'."""
    return build_citation_label(section, chunk=chunk).canonical_citation
