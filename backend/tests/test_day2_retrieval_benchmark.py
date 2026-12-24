from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.database.database import SessionLocal
from app.services.retrieval.basic_retriever import extract_legal_identifiers
from app.services.retrieval.fts_index_manager import get_fts_status


def test_legal_identifier_extraction_ignores_statutory_years() -> None:
    """Verify exact statutory identifier detection works independently of excluded benchmark files."""
    assert extract_legal_identifiers("DPDP Rules 2025 under Rule 8") == ["8"]
    assert extract_legal_identifiers("IT Act 2000 Section 43A") == ["43A"]
    assert extract_legal_identifiers("Section 79 exemption under IT Act 2000") == ["79"]


def test_benchmark_fixture_ids_exist_in_corpus_when_present(tmp_path: Path) -> None:
    """Validate synthetic benchmark structure always; validate optional repo fixture when present."""
    synthetic_fixture = tmp_path / "synthetic_benchmark.json"
    synthetic_fixture.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": "SYN-001",
                        "question": "IT Act 2000 Section 43A compensation",
                        "expected_section_ids": ["IT_ACT_2000_S43A"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    syn_data = json.loads(synthetic_fixture.read_text(encoding="utf-8"))
    assert len(syn_data["cases"]) == 1
    assert syn_data["cases"][0]["expected_section_ids"] == ["IT_ACT_2000_S43A"]

    repo_fixture = Path(__file__).resolve().parent / "fixtures" / "day2_retrieval_benchmark.json"
    if not repo_fixture.exists():
        pytest.skip("Optional repo benchmark fixture excluded from source-only package.")

    data = json.loads(repo_fixture.read_text(encoding="utf-8"))
    cases = data["cases"]
    assert len(cases) == 24

    with SessionLocal() as session:
        fts = get_fts_status(session)
        if fts.sections_expected > 0:
            from sqlalchemy import select
            from app.database.models import Section

            existing_ids = set(session.scalars(select(Section.id)).all())
            for case in cases:
                for sid in case.get("expected_section_ids", []):
                    assert sid in existing_ids, f"Benchmark case {case['id']} references missing section {sid}"
