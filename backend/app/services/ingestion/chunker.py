from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from app.services.ingestion.section_parser import ParsedProvision

CHUNKER_VERSION = "day2_section_aware_v2"
PARSER_VERSION = "day2_v1"
DEFAULT_MAX_CHUNK_CHARS = 3_200
DEFAULT_TARGET_CHUNK_CHARS = 2_400
DEFAULT_OVERLAP_CHARS = 120

_SUBSECTION_BOUNDARY_RE = re.compile(r"(?m)^(?=\(\d+[A-Za-z]*\)\s)")
_SUBSECTION_LABEL_RE = re.compile(r"(?m)^(\(\d+[A-Za-z]*\))")
_CLAUSE_LABEL_RE = re.compile(r"(?m)^(\([a-z]{1,3}\)|\([ivxlcdm]+\))")


@dataclass(frozen=True)
class ChunkingProfile:
    chunker_version: str = CHUNKER_VERSION
    parser_version: str = PARSER_VERSION
    max_chars: int = DEFAULT_MAX_CHUNK_CHARS
    target_chars: int = DEFAULT_TARGET_CHUNK_CHARS
    clause_fallback_overlap_chars: int = DEFAULT_OVERLAP_CHARS


@dataclass(frozen=True)
class LegalChunk:
    id: str
    document_id: str
    section_id: str
    chunk_index: int
    text: str
    page_start: int
    page_end: int
    token_count: int
    metadata: dict[str, object] = field(default_factory=dict)
    text_hash: str = ""


def _estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def _extract_structural_labels(text: str) -> tuple[list[str], list[str]]:
    subsections = list(dict.fromkeys(_SUBSECTION_LABEL_RE.findall(text)))
    clauses = list(dict.fromkeys(_CLAUSE_LABEL_RE.findall(text)))
    return subsections, clauses


def _split_oversized_segment(seg: str, max_chars: int, overlap_chars: int) -> tuple[list[str], bool]:
    """Split an oversized single segment safely on line/word boundaries without losing text."""
    lines = [ln for ln in seg.splitlines() if ln.strip()]
    if len(lines) > 1 and all(len(ln) <= max_chars for ln in lines):
        parts: list[str] = []
        buf: list[str] = []
        buf_len = 0
        for ln in lines:
            added = len(ln) + (1 if buf else 0)
            if buf and buf_len + added > max_chars:
                parts.append("\n".join(buf))
                buf = [ln]
                buf_len = len(ln)
            else:
                buf.append(ln)
                buf_len += added
        if buf:
            parts.append("\n".join(buf))
        return parts, False

    words = seg.split(" ")
    chunks: list[str] = []
    idx = 0
    used_overlap = False
    while idx < len(words):
        buf = []
        buf_len = 0
        start_idx = idx
        while idx < len(words):
            w = words[idx]
            added = len(w) + (1 if buf else 0)
            if buf and buf_len + added > max_chars:
                break
            buf.append(w)
            buf_len += added
            idx += 1
        chunk_str = " ".join(buf)
        chunks.append(chunk_str)
        if idx < len(words) and overlap_chars > 0:
            # Backtrack slightly by word count up to overlap_chars only for long unbroken clauses
            overlap_len = 0
            back = 0
            while back < len(buf) - 1 and overlap_len + len(buf[-1 - back]) + 1 <= overlap_chars:
                overlap_len += len(buf[-1 - back]) + 1
                back += 1
            if back > 0 and idx - back > start_idx:
                idx -= back
                used_overlap = True
    return chunks, used_overlap


def _split_long_provision(
    text: str,
    max_chars: int,
    target_chars: int,
    overlap_chars: int,
) -> tuple[list[str], bool, bool]:
    """Split an exceptionally long provision at subsection/clause/paragraph boundaries."""
    if len(text) <= max_chars:
        return [text], False, False

    segments = [seg.strip() for seg in _SUBSECTION_BOUNDARY_RE.split(text) if seg.strip()]
    split_on_subsection = len(segments) > 1
    if len(segments) <= 1:
        segments = [seg.strip() for seg in text.split("\n\n") if seg.strip()]
    if len(segments) <= 1:
        segments = [seg.strip() for seg in text.splitlines() if seg.strip()]

    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0
    used_overlap = False
    soft_limit = min(max_chars, max(target_chars, max_chars))

    for seg in segments:
        if len(seg) > max_chars:
            if current_parts:
                chunks.append("\n".join(current_parts).strip())
                current_parts = []
                current_len = 0
            sub_chunks, seg_overlap = _split_oversized_segment(seg, max_chars=max_chars, overlap_chars=overlap_chars)
            chunks.extend(sub_chunks)
            used_overlap = used_overlap or seg_overlap
            continue

        added_len = len(seg) + (1 if current_parts else 0)
        if current_parts and current_len + added_len > soft_limit:
            chunks.append("\n".join(current_parts).strip())
            current_parts = [seg]
            current_len = len(seg)
        else:
            current_parts.append(seg)
            current_len += added_len

    if current_parts:
        chunks.append("\n".join(current_parts).strip())

    return (chunks or [text]), split_on_subsection, used_overlap


def _resolve_chunk_page_span(
    chunk_text: str,
    provision: ParsedProvision,
    page_texts: dict[int, str] | None,
) -> tuple[int, int, str]:
    """Narrow chunk page range only when reliably supported by actual page text offsets."""
    if provision.page_start == provision.page_end or not page_texts:
        precision = (
            "exact_chunk_page_span"
            if provision.page_start == provision.page_end
            else "provision_page_span"
        )
        return provision.page_start, provision.page_end, precision

    lines = [ln.strip() for ln in chunk_text.splitlines() if len(ln.strip()) >= 18]
    if not lines:
        return provision.page_start, provision.page_end, "provision_page_span"

    first_anchor = re.sub(r"\s+", " ", lines[0])[:64]
    last_anchor = re.sub(r"\s+", " ", lines[-1])[:64]

    matched_start: int | None = None
    matched_end: int | None = None

    for pnum in range(provision.page_start, provision.page_end + 1):
        norm_page = re.sub(r"\s+", " ", page_texts.get(pnum, ""))
        if not norm_page:
            continue
        if matched_start is None and first_anchor in norm_page:
            matched_start = pnum
        if last_anchor in norm_page:
            matched_end = pnum

    if (
        matched_start is not None
        and matched_end is not None
        and provision.page_start <= matched_start <= matched_end <= provision.page_end
    ):
        return matched_start, matched_end, "exact_chunk_page_span"

    return provision.page_start, provision.page_end, "provision_page_span"


def chunk_provision(
    provision: ParsedProvision,
    max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    profile: ChunkingProfile | None = None,
    page_texts: dict[int, str] | None = None,
) -> list[LegalChunk]:
    """Create deterministic section-aware chunks for a single parsed statutory provision."""
    text = provision.full_text.strip()
    if not text:
        return []

    active_profile = profile or ChunkingProfile(max_chars=max_chars)
    effective_max = max_chars if profile is None else active_profile.max_chars

    pieces, split_on_subsection, used_overlap = _split_long_provision(
        text,
        max_chars=effective_max,
        target_chars=min(active_profile.target_chars, effective_max),
        overlap_chars=active_profile.clause_fallback_overlap_chars,
    )
    total_parts = len(pieces)
    result: list[LegalChunk] = []

    for index, piece in enumerate(pieces, start=1):
        chunk_id = f"{provision.id}_C{index:02d}"
        text_hash = hashlib.sha256(piece.encode("utf-8")).hexdigest()
        c_start, c_end, precision = _resolve_chunk_page_span(piece, provision, page_texts)
        subsection_labels, clause_labels = _extract_structural_labels(piece)

        metadata: dict[str, object] = {
            "provision_number": provision.provision_number,
            "provision_type": provision.provision_type,
            "heading": provision.heading,
            "part_name": provision.part_name,
            "chapter_name": provision.chapter_name,
            "hierarchy_path": provision.hierarchy_path,
            "parse_status": provision.parse_status,
            "parse_confidence": provision.parse_confidence,
            "chunk_part": index,
            "chunk_total_parts": total_parts,
            "chunker_version": active_profile.chunker_version,
            "parser_version": active_profile.parser_version,
            "page_span_precision": precision,
            "subsection_boundary_preserved": split_on_subsection or total_parts == 1,
            "subsection_labels": subsection_labels,
            "clause_labels": clause_labels,
            "overlap_chars": active_profile.clause_fallback_overlap_chars if used_overlap and total_parts > 1 else 0,
        }
        result.append(
            LegalChunk(
                id=chunk_id,
                document_id=provision.document_id,
                section_id=provision.id,
                chunk_index=index,
                text=piece,
                page_start=c_start,
                page_end=c_end,
                token_count=_estimate_tokens(piece),
                metadata=metadata,
                text_hash=text_hash,
            )
        )
    return result


def chunk_provisions(
    provisions: list[ParsedProvision],
    max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
    profile: ChunkingProfile | None = None,
    page_texts: dict[int, str] | None = None,
) -> list[LegalChunk]:
    """Chunk provisions independently without ever merging unrelated top-level sections."""
    chunks: list[LegalChunk] = []
    for provision in provisions:
        chunks.extend(
            chunk_provision(
                provision,
                max_chars=max_chars,
                profile=profile,
                page_texts=page_texts,
            )
        )
    return chunks
