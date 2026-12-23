from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT
from app.database.database import SessionLocal
from app.database.models import Document, Section

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "day3_legal_evaluation_40.json"
EXPECTED_CATEGORIES = {
    "exact_identifier": 8,
    "conceptual_paraphrase": 10,
    "cross_instrument": 8,
    "definitions_and_schedules": 6,
    "ambiguous_provision": 4,
    "out_of_scope_or_unanswerable": 4,
}


def test_day3_evaluation_dataset_structure_and_corpus_ids() -> None:
    assert FIXTURE_PATH.exists()
    payload = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    cases = payload["cases"]

    assert payload["total_questions"] == 40
    assert len(cases) == 40

    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))

    norm_questions = [" ".join(c["question"].strip().lower().split()) for c in cases]
    assert all(norm_questions)
    assert len(norm_questions) == len(set(norm_questions))

    cat_counts = Counter(c["category"] for c in cases)
    assert dict(cat_counts) == EXPECTED_CATEGORIES

    with SessionLocal() as session:
        assert isinstance(session, Session)
        db_docs = {d.id: d for d in session.scalars(select(Document)).all()}
        db_sections = {s.id: s for s in session.scalars(select(Section)).all()}

    if not db_sections:
        # Fallback check if running on an uningested clean environment; in this workspace DB is populated.
        assert (PROJECT_ROOT / "storage" / "niyam.db").exists()
        return

    instruments_used: set[str] = set()
    for case in cases:
        primary = case["expected_primary_section_ids"]
        secondary = case["accepted_secondary_section_ids"]
        closest = case["expected_closest_section_ids"]

        if case["expected_answerable"]:
            assert case["expected_refusal_reason"] is None
            assert len(primary) >= 1
        else:
            assert case["expected_refusal_reason"] in {
                "out_of_scope",
                "no_evidence",
                "insufficient_evidence",
                "ambiguous_provision",
            }
            assert primary == []
            assert secondary == []

        assert len(primary) == len(set(primary))
        assert len(secondary) == len(set(secondary))
        assert len(closest) == len(set(closest))
        assert not (set(primary) & set(secondary))

        for sid in primary + secondary + closest:
            assert sid in db_sections, f"Missing corpus section_id '{sid}' for {case['id']}"
            instruments_used.add(db_sections[sid].document_id)

        for sp in case["source_pages"]:
            assert sp["document_id"] in db_docs
            assert 1 <= sp["page_start"] <= sp["page_end"]
            assert any(
                db_sections[sid].document_id == sp["document_id"]
                and db_sections[sid].page_start == sp["page_start"]
                and db_sections[sid].page_end == sp["page_end"]
                for sid in (primary + secondary + closest)
            ), f"Page range mismatch in {case['id']}: {sp}"

    assert instruments_used == {"IT_ACT_2000", "DPDP_ACT_2023", "SPDI_RULES_2011", "DPDP_RULES_2025"}
