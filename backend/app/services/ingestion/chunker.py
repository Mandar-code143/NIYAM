from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from app.services.ingestion.section_parser import ParsedProvision

DEFAULT_MAX_CHUNK_CHARS = 3_200
_SUBSECTION_BOUNDARY_RE = re.compile(r"(?m)^(?=\(\d+[A-Za-z]*\)\s)")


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
    # Deterministic lightweight approximation (~4 chars/token) for Day 1 metadata.
    return max(1, (len(text) + 3) // 4)


def _split_long_provision(text: str, max_chars: int) -> list[str]:
    """Split an exceptionally long statutory provision at subsection or paragraph boundaries."""
    if len(text) <= max_chars:
        return [text]

    segments = [seg.strip() for seg in _SUBSECTION_BOUNDARY_RE.split(text) if seg.strip()]
    if len(segments) <= 1:
        segments = [seg.strip() for seg in text.split("\n\n") if seg.strip()]
    if len(segments) <= 1:
        segments = [seg.strip() for seg in text.splitlines() if seg.strip()]

    chunks: list[str] = []
    current_parts: list[str] = []
    current_len = 0

    for seg in segments:
        if len(seg) > max_chars:
            if current_parts:
                chunks.append("\n".join(current_parts).strip())
                current_parts = []
                current_len = 0
            # Split oversized single segment cleanly on line/word boundaries
            words = seg.split(" ")
            buf: list[str] = []
            buf_len = 0
            for word in words:
                added = len(word) + (1 if buf else 0)
                if buf and buf_len + added > max_chars:
                    chunks.append(" ".join(buf))
                    buf = [word]
                    buf_len = len(word)
                else:
                    buf.append(word)
                    buf_len += added
            if buf:
                chunks.append(" ".join(buf))
            continue

        added_len = len(seg) + (1 if current_parts else 0)
        if current_parts and current_len + added_len > max_chars:
            chunks.append("\n".join(current_parts).strip())
            current_parts = [seg]
            current_len = len(seg)
        else:
            current_parts.append(seg)
            current_len += added_len

    if current_parts:
        chunks.append("\n".join(current_parts).strip())

    return chunks or [text]


def chunk_provision(provision: ParsedProvision, max_chars: int = DEFAULT_MAX_CHUNK_CHARS) -> list[LegalChunk]:
    """Create deterministic legal-aware chunks for a single parsed statutory provision."""
    text = provision.full_text.strip()
    if not text:
        return []

    pieces = _split_long_provision(text, max_chars=max_chars)
    total_parts = len(pieces)
    result: list[LegalChunk] = []

    for index, piece in enumerate(pieces, start=1):
        chunk_id = f"{provision.id}_C{index:02d}"
        text_hash = hashlib.sha256(piece.encode("utf-8")).hexdigest()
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
        }
        result.append(
            LegalChunk(
                id=chunk_id,
                document_id=provision.document_id,
                section_id=provision.id,
                chunk_index=index,
                text=piece,
                page_start=provision.page_start,
                page_end=provision.page_end,
                token_count=_estimate_tokens(piece),
                metadata=metadata,
                text_hash=text_hash,
            )
        )
    return result


def chunk_provisions(
    provisions: list[ParsedProvision],
    max_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> list[LegalChunk]:
    """Chunk provisions independently without ever merging unrelated top-level sections."""
    chunks: list[LegalChunk] = []
    for provision in provisions:
        chunks.extend(chunk_provision(provision, max_chars=max_chars))
    return chunks
