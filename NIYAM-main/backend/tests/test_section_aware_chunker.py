from __future__ import annotations

import re

from app.services.ingestion.chunker import (
    CHUNKER_VERSION,
    ChunkingProfile,
    chunk_provision,
)
from app.services.ingestion.section_parser import ParsedProvision


def _prov(
    prov_id: str,
    prov_type: str,
    num: str,
    text: str,
    p_start: int = 1,
    p_end: int = 1,
) -> ParsedProvision:
    return ParsedProvision(
        id=prov_id,
        document_id="DOC",
        provision_type=prov_type,
        provision_number=num,
        heading=f"Heading {num}",
        part_name=None,
        chapter_name="CHAPTER II",
        hierarchy_path=f"CHAPTER II / {prov_type.upper()} {num}",
        full_text=text,
        page_start=p_start,
        page_end=p_end,
        parse_confidence=0.95,
        parse_status="parsed",
        warnings=[],
        text_hash="x" * 64,
    )


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def test_chunk_integrity_reconstructs_full_text_without_loss() -> None:
    text = (
        "(1) A Data Fiduciary shall implement reasonable security safeguards to protect personal data "
        "including encryption and access control across every computer resource.\n"
        "(2) In the event of a personal data breach, the Data Fiduciary shall notify the Board and each "
        "affected Data Principal in the prescribed manner.\n"
        "(3) A Data Fiduciary shall erase personal data upon withdrawal of consent unless retention is "
        "necessary for compliance with any law for the time being in force."
    )
    p = _prov("DOC_S8", "section", "8", text, p_start=7, p_end=8)
    profile = ChunkingProfile(max_chars=220, target_chars=200, clause_fallback_overlap_chars=0)
    chunks = chunk_provision(p, profile=profile)
    assert len(chunks) == 3
    assert [c.chunk_index for c in chunks] == [1, 2, 3]
    assert all(c.section_id == "DOC_S8" for c in chunks)
    assert all(c.metadata["chunker_version"] == CHUNKER_VERSION for c in chunks)
    assert chunks[0].metadata["subsection_labels"] == ["(1)"]
    assert chunks[1].metadata["subsection_labels"] == ["(2)"]
    assert chunks[2].metadata["subsection_labels"] == ["(3)"]

    reconstructed = _normalize_ws("\n".join(c.text for c in chunks))
    assert reconstructed == _normalize_ws(text)


def test_exact_vs_provision_page_span_precision() -> None:
    p1_text = "(1) Alpha obligation on page ten with distinctive statutory phrasing for anchor matching."
    p2_text = "(2) Beta obligation on page eleven with separate distinctive statutory phrasing."
    full = f"{p1_text}\n{p2_text}"
    p = _prov("DOC_S10", "section", "10", full, p_start=10, p_end=11)

    # With page_texts provided, chunk 1 maps to p.10 and chunk 2 maps to p.11
    chunks_exact = chunk_provision(
        p,
        profile=ChunkingProfile(max_chars=110, target_chars=100),
        page_texts={10: p1_text, 11: p2_text},
    )
    assert len(chunks_exact) == 2
    assert (chunks_exact[0].page_start, chunks_exact[0].page_end) == (10, 10)
    assert chunks_exact[0].metadata["page_span_precision"] == "exact_chunk_page_span"
    assert (chunks_exact[1].page_start, chunks_exact[1].page_end) == (11, 11)
    assert chunks_exact[1].metadata["page_span_precision"] == "exact_chunk_page_span"

    # Without page_texts, safely retains provision-level span without guessing
    chunks_prov = chunk_provision(
        p,
        profile=ChunkingProfile(max_chars=110, target_chars=100),
        page_texts=None,
    )
    assert (chunks_prov[0].page_start, chunks_prov[0].page_end) == (10, 11)
    assert chunks_prov[0].metadata["page_span_precision"] == "provision_page_span"


def test_definitions_schedules_unicode_and_oversized_clause() -> None:
    unicode_def = (
        "2. Definitions.\u2014 (a) \u201cpersonal data\u201d means any data about an individual;\n"
        "(b) \u201cData Fiduciary\u201d means any person determining the purpose and means."
    )
    def_chunks = chunk_provision(_prov("DOC_S2", "section", "2", unicode_def))
    assert len(def_chunks) == 1
    assert "\u201cpersonal data\u201d" in def_chunks[0].text

    sched_text = "FIRST SCHEDULE\n1. Company incorporated in India.\n2. Net worth not less than two crore."
    sched_chunks = chunk_provision(_prov("DOC_SCH1", "schedule", "FIRST SCHEDULE", sched_text))
    assert sched_chunks[0].metadata["provision_type"] == "schedule"

    oversized_clause = "(1) " + ("statutory_word " * 120)
    split_chunks = chunk_provision(
        _prov("DOC_S99", "section", "99", oversized_clause),
        profile=ChunkingProfile(max_chars=300, target_chars=250, clause_fallback_overlap_chars=40),
    )
    assert len(split_chunks) >= 3
    assert all(len(c.text) <= 300 for c in split_chunks)
