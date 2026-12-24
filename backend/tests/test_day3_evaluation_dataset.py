from __future__ import annotations

from collections import Counter
import json
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, get_settings
from app.database.database import SessionLocal
from app.database.models import Document, Section

EXPECTED_CATEGORIES = {
    "exact_identifier": 8,
    "conceptual_paraphrase": 10,
    "cross_instrument": 8,
    "definitions_and_schedules": 6,
    "ambiguous_provision": 4,
    "out_of_scope_or_unanswerable": 4,
}


def _resolve_available_eval_fixture() -> Path | None:
    runtime_path = get_settings().eval_fixture_path
    if runtime_path.is_file():
        return runtime_path
    repo_dev_fixture = Path(__file__).resolve().parent / "fixtures" / "day3_legal_evaluation_40.json"
    if repo_dev_fixture.is_file():
        return repo_dev_fixture
    return None


def test_day3_evaluation_validator_accepts_synthetic_fixture(tmp_path: Path) -> None:
    """Test dataset validator schema logic using synthetic data without requiring excluded production JSON."""
    from scripts.validate_day3_evaluation_set import validate_day3_dataset

    from app.database.database import create_database_engine, init_database
    from sqlalchemy.orm import sessionmaker

    db_file = tmp_path / "val_syn.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with sf() as s:
        s.add(
            Document(
                id="IT_ACT_2000",
                title="Information Technology Act, 2000",
                short_title="IT Act, 2000",
                document_type="act",
                jurisdiction="India",
                year=2000,
                issuing_authority="MeitY",
                official_url="https://indiacode.gov.in/handle/123456789/496511",
                ingestion_status="completed",
                extraction_status="completed",
            )
        )
        s.add(
            Section(
                id="IT_ACT_2000_S43A",
                document_id="IT_ACT_2000",
                provision_type="section",
                provision_number="43A",
                heading="Compensation for failure to protect data",
                full_text="Synthetic test provision text.",
                hierarchy_path="CHAPTER IX / SECTION 43A",
                page_start=1,
                page_end=1,
                parse_status="parsed",
                parse_confidence=0.95,
                text_hash="s" * 64,
            )
        )
        s.commit()

        bad_fixture = tmp_path / "bad_count.json"
        bad_fixture.write_text(
            json.dumps(
                {
                    "dataset_id": "synthetic_bad",
                    "dataset_version": "1.0",
                    "total_questions": 1,
                    "corpus_documents": ["IT_ACT_2000"],
                    "cases": [
                        {
                            "id": "SYN-001",
                            "category": "exact_identifier",
                            "difficulty": "easy",
                            "question": "What does Section 43A state?",
                            "expected_answerable": True,
                            "expected_refusal_reason": None,
                            "expected_primary_section_ids": ["IT_ACT_2000_S43A"],
                            "accepted_secondary_section_ids": [],
                            "expected_closest_section_ids": [],
                            "source_pages": [{"document_id": "IT_ACT_2000", "page_start": 1, "page_end": 1}],
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        result = validate_day3_dataset(s, bad_fixture)
        assert result["valid"] is False
        assert any("Expected exactly 40 cases" in err for err in result["errors"])  # type: ignore[operator]
    engine.dispose()


def test_day3_evaluation_dataset_structure_and_corpus_ids() -> None:
    fixture_path = _resolve_available_eval_fixture()
    if fixture_path is None:
        pytest.skip(
            "Runtime 40-question evaluation dataset not provisioned yet "
            "(run scripts/bootstrap_evaluation_data.py)."
        )

    payload = json.loads(fixture_path.read_text(encoding="utf-8"))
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
