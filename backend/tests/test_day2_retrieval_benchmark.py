from __future__ import annotations

import json
from pathlib import Path

from app.database.database import SessionLocal
from app.services.retrieval.basic_retriever import extract_legal_identifiers
from app.services.retrieval.fts_index_manager import get_fts_status


def test_day2_benchmark_fixture_ids_exist_in_corpus() -> None:
    fixture = Path(__file__).resolve().parent / "fixtures" / "day2_retrieval_benchmark.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    cases = data["cases"]
    assert len(cases) == 24

    # Statutory year tokens must never be misclassified as section/rule identifiers
    assert extract_legal_identifiers("DPDP Rules 2025 under Rule 8") == ["8"]
    assert extract_legal_identifiers("IT Act 2000 Section 43A") == ["43A"]

    # Verify expected IDs against populated corpus when present
    with SessionLocal() as session:
        fts = get_fts_status(session)
        if fts.sections_expected > 0:
            from sqlalchemy import select
            from app.database.models import Section

            existing_ids = set(session.scalars(select(Section.id)).all())
            for case in cases:
                for sid in case.get("expected_section_ids", []):
                    assert sid in existing_ids, f"Benchmark case {case['id']} references missing section {sid}"
