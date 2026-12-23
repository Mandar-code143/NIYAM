from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database.database import create_database_engine, init_database
from app.database.models import Chunk, Document, Section
from app.services.evaluation.evaluation_runner import evaluation_coordinator
from app.services.evaluation.evaluation_store import EvaluationStore, compare_evaluation_runs
from app.services.generation.gemini_service import (
    GeminiAnswerPayload,
    GeminiCitationRef,
    GeminiClaimPayload,
    GeminiGenerationError,
)


class _MockEvalLLM:
    def __init__(self, fail_second: bool = False) -> None:
        self.fail_second = fail_second
        self.calls = 0

    def generate_answer(self, question: str, passages):
        self.calls += 1
        if self.fail_second and self.calls == 2:
            raise GeminiGenerationError("503 UNAVAILABLE upstream quota spike")
        sec_id = passages[0].section_id if passages else "IT_ACT_2000_S43A"
        return (
            GeminiAnswerPayload(
                answerable=True,
                answer=f"Grounded response citing {sec_id}.",
                claims=[GeminiClaimPayload(text="Grounded claim", citation_ids=[sec_id])],
                citations=[GeminiCitationRef(section_id=sec_id)],
            ),
            "gemini-2.5-flash",
        )


def _seed_eval_fixture_and_db(tmp_path: Path) -> tuple[sessionmaker, Path, Settings]:
    db_file = tmp_path / "eval_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with sf() as s:
        doc = Document(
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
            page_count=44,
        )
        sec1 = Section(
            id="IT_ACT_2000_S43A",
            document_id="IT_ACT_2000",
            provision_type="section",
            provision_number="43A",
            heading="Compensation for failure to protect data",
            full_text="43A. Where a body corporate handles sensitive personal data and fails to implement reasonable security practices...",
            hierarchy_path="CHAPTER IX / SECTION 43A",
            page_start=21,
            page_end=22,
            parse_status="parsed",
            parse_confidence=0.95,
            text_hash="h43a" * 16,
        )
        sec2 = Section(
            id="IT_ACT_2000_S79",
            document_id="IT_ACT_2000",
            provision_type="section",
            provision_number="79",
            heading="Exemption from liability of intermediary in certain cases",
            full_text="79. An intermediary shall not be liable for third party information if due diligence is observed.",
            hierarchy_path="CHAPTER XII / SECTION 79",
            page_start=32,
            page_end=32,
            parse_status="parsed",
            parse_confidence=0.95,
            text_hash="h79_" * 16,
        )
        ch1 = Chunk(
            id="IT_ACT_2000_S43A_C01",
            document_id="IT_ACT_2000",
            section_id="IT_ACT_2000_S43A",
            chunk_index=1,
            text=sec1.full_text,
            page_start=21,
            page_end=22,
            text_hash=sec1.text_hash,
        )
        ch2 = Chunk(
            id="IT_ACT_2000_S79_C01",
            document_id="IT_ACT_2000",
            section_id="IT_ACT_2000_S79",
            chunk_index=1,
            text=sec2.full_text,
            page_start=32,
            page_end=32,
            text_hash=sec2.text_hash,
        )
        s.add_all([doc, sec1, sec2, ch1, ch2])
        s.commit()

    fixture_path = tmp_path / "fixture.json"
    fixture_payload = {
        "dataset_id": "test_eval_ds",
        "dataset_version": "1.0",
        "total_questions": 3,
        "cases": [
            {
                "id": "T-001",
                "category": "exact_identifier",
                "difficulty": "easy",
                "question": "What does Section 43A of the IT Act cover?",
                "expected_answerable": True,
                "expected_refusal_reason": None,
                "expected_primary_section_ids": ["IT_ACT_2000_S43A"],
                "accepted_secondary_section_ids": [],
                "expected_closest_section_ids": [],
            },
            {
                "id": "T-002",
                "category": "exact_identifier",
                "difficulty": "easy",
                "question": "When is an intermediary exempt under Section 79 of the IT Act?",
                "expected_answerable": True,
                "expected_refusal_reason": None,
                "expected_primary_section_ids": ["IT_ACT_2000_S79"],
                "accepted_secondary_section_ids": [],
                "expected_closest_section_ids": [],
            },
            {
                "id": "T-003",
                "category": "out_of_scope_or_unanswerable",
                "difficulty": "easy",
                "question": "What are grounds for divorce under the Hindu Marriage Act?",
                "expected_answerable": False,
                "expected_refusal_reason": "out_of_scope",
                "expected_primary_section_ids": [],
                "accepted_secondary_section_ids": [],
                "expected_closest_section_ids": [],
            },
        ],
    }
    fixture_path.write_text(json.dumps(fixture_payload), encoding="utf-8")
    cfg = Settings(
        database_url=f"sqlite:///{db_file.as_posix()}",
        gemini_api_key="test-key",
        gemini_model="gemini-2.5-flash",
        cors_origins=("http://localhost:3000",),
    )
    return sf, fixture_path, cfg


def test_retrieval_only_selected_cases_and_partial_llm_error_handling(tmp_path: Path) -> None:
    sf, fixture_path, cfg = _seed_eval_fixture_and_db(tmp_path)
    reports_dir = tmp_path / "reports"

    with sf() as s:
        # 1. Retrieval-only mode runs all cases cleanly with zero LLM calls
        rep_ret = evaluation_coordinator.execute_and_persist(
            session=s,
            mode="retrieval_only",
            enable_semantic=False,
            fixture_path=fixture_path,
            reports_dir=reports_dir,
            settings=cfg,
        )
        assert rep_ret["status"] == "completed"
        assert rep_ret["total_cases"] == 3
        assert rep_ret["passed_cases"] == 3
        assert rep_ret["error_cases"] == 0
        assert rep_ret["aggregate_metrics"]["primary_recall_at_8"] == 1.0

        # 2. Full-answer mode with simulated 503 failure on second case -> explicit partial status!
        mock_llm = _MockEvalLLM(fail_second=True)
        rep_part = evaluation_coordinator.execute_and_persist(
            session=s,
            mode="full_answer",
            enable_semantic=False,
            fixture_path=fixture_path,
            reports_dir=reports_dir,
            llm_service=mock_llm,
            settings=cfg,
        )
        assert rep_part["status"] == "partial"
        assert rep_part["error_cases"] == 1
        assert rep_part["passed_cases"] == 2
        assert rep_part["cases"][1]["execution_status"] == "error"
        assert rep_part["cases"][1]["outcome"] == "error"

        # 3. Selected cases mode + compatibility comparison
        rep_sel = evaluation_coordinator.execute_and_persist(
            session=s,
            mode="selected_cases",
            case_ids=["T-001"],
            include_llm=False,
            enable_semantic=False,
            fixture_path=fixture_path,
            reports_dir=reports_dir,
            settings=cfg,
        )
        assert rep_sel["total_cases"] == 1
        assert rep_sel["cases"][0]["case_id"] == "T-001"

        cmp_diff = compare_evaluation_runs(rep_ret, rep_sel)
        assert cmp_diff["comparable"] is False
        assert any("Run modes differ" in w for w in cmp_diff["warnings"])

        store = EvaluationStore(reports_dir=reports_dir)
        csv_text = store.export_csv(rep_ret["run_id"])
        assert "T-001" in csv_text
        assert "IT_ACT_2000_S43A" in csv_text
