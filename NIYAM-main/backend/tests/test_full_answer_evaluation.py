from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import func, select

from app.database.models import Answer, Thread
from app.services.evaluation.evaluation_store import compare_evaluation_runs
from app.services.evaluation.evaluator import run_evaluation_suite
from app.services.generation.gemini_service import (
    GeminiAnswerPayload,
    GeminiCitationRef,
    GeminiClaimPayload,
)
from tests.test_evaluation_runner import _seed_eval_fixture_and_db


class _FakeFullAnswerLlm:
    def __init__(self, *, fabricate_for_q2: bool = False, irrelevant_for_q2: bool = False) -> None:
        self.fabricate_for_q2 = fabricate_for_q2
        self.irrelevant_for_q2 = irrelevant_for_q2

    def generate_answer(self, question: str, passages):
        if "43A" in question or "sensitive personal data" in question.lower():
            return (
                GeminiAnswerPayload(
                    answerable=True,
                    answer="Section 43A applies to sensitive personal data protection.",
                    claims=[
                        GeminiClaimPayload(
                            text="Compensation applies for negligence.",
                            citation_ids=["IT_ACT_2000_S43A"],
                        )
                    ],
                    citations=[GeminiCitationRef(section_id="IT_ACT_2000_S43A")],
                ),
                "mock-model",
            )
        if self.fabricate_for_q2:
            return (
                GeminiAnswerPayload(
                    answerable=True,
                    answer="Fabricated claim.",
                    claims=[GeminiClaimPayload(text="Bad", citation_ids=["FAKE_S999"])],
                    citations=[GeminiCitationRef(section_id="FAKE_S999")],
                ),
                "mock-model",
            )
        if self.irrelevant_for_q2:
            return (
                GeminiAnswerPayload(
                    answerable=True,
                    answer="Cites wrong section.",
                    claims=[GeminiClaimPayload(text="Wrong", citation_ids=["IT_ACT_2000_S43A"])],
                    citations=[GeminiCitationRef(section_id="IT_ACT_2000_S43A")],
                ),
                "mock-model",
            )
        return (
            GeminiAnswerPayload(
                answerable=True,
                answer="Section 79 exempts an intermediary from third-party liability when due diligence is observed.",
                claims=[GeminiClaimPayload(text="Intermediary exemption applies with due diligence.", citation_ids=["IT_ACT_2000_S79"])],
                citations=[GeminiCitationRef(section_id="IT_ACT_2000_S79")],
            ),
            "mock-model",
        )


def test_full_answer_citation_accuracy_and_thread_isolation(tmp_path: Path) -> None:
    sf, fixture_path, cfg = _seed_eval_fixture_and_db(tmp_path)

    with sf() as session:
        pre_threads = int(session.scalar(select(func.count(Thread.id))) or 0)
        pre_answers = int(session.scalar(select(func.count(Answer.id))) or 0)

        # 1. Passing 100% citation accuracy run
        ok_report = run_evaluation_suite(
            session=session,
            mode="full_answer",
            enable_semantic=False,
            fixture_path=fixture_path,
            llm_service=_FakeFullAnswerLlm(),
            settings=cfg,
        )
        assert ok_report["status"] == "completed"
        assert ok_report["passed_cases"] == 3
        agg = ok_report["aggregate_metrics"]
        assert agg["overall_citation_accuracy"] == 1.0
        assert agg["meets_cehpoint_80_target"] is True
        assert agg["correct_refusal_rate"] == 1.0

        # Ensure evaluation did NOT pollute user threads or answers tables
        assert int(session.scalar(select(func.count(Thread.id))) or 0) == pre_threads
        assert int(session.scalar(select(func.count(Answer.id))) or 0) == pre_answers

        # 2. Fabricated citation must NEVER pass and drops citation existence/accuracy
        fab_report = run_evaluation_suite(
            session=session,
            mode="full_answer",
            enable_semantic=False,
            fixture_path=fixture_path,
            llm_service=_FakeFullAnswerLlm(fabricate_for_q2=True),
            settings=cfg,
        )
        c2_fab = next(c for c in fab_report["cases"] if c["case_id"] == "T-002")
        assert c2_fab["outcome"] == "failed"

        # 3. Irrelevant existing citation drops relevance precision & overall citation accuracy
        irr_report = run_evaluation_suite(
            session=session,
            mode="full_answer",
            enable_semantic=False,
            fixture_path=fixture_path,
            llm_service=_FakeFullAnswerLlm(irrelevant_for_q2=True),
            settings=cfg,
        )
        c2_irr = next(c for c in irr_report["cases"] if c["case_id"] == "T-002")
        assert c2_irr["outcome"] == "failed"
        assert irr_report["aggregate_metrics"]["overall_citation_accuracy"] == 0.5
        assert irr_report["aggregate_metrics"]["meets_cehpoint_80_target"] is False

        # 4. Incompatible comparison between retrieval_only and full_answer flagged cleanly
        ret_report = run_evaluation_suite(
            session=session,
            mode="retrieval_only",
            enable_semantic=False,
            fixture_path=fixture_path,
            settings=cfg,
        )
        cmp_res = compare_evaluation_runs(ret_report, ok_report)
        assert cmp_res["comparable"] is False
        assert len(cmp_res["warnings"]) >= 1


def test_fused_to_llm_passages_expands_split_schedule_context(tmp_path: Path) -> None:
    from app.database.database import create_database_engine, init_database
    from app.database.models import Document, Section
    from app.services.research_pipeline import _fused_to_llm_passages
    from app.services.retrieval.hybrid_retriever import FusedCandidate

    db_file = tmp_path / "expand_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    from sqlalchemy.orm import sessionmaker

    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with sf() as session:
        session.add(
            Document(
                id="DPDP_RULES_2025",
                title="DPDP Rules, 2025",
                short_title="DPDP Rules, 2025",
                document_type="rules",
                jurisdiction="India",
                year=2025,
                issuing_authority="MeitY",
                official_url="https://www.meity.gov.in",
                ingestion_status="completed",
                extraction_status="completed",
                page_count=41,
            )
        )
        full_body = "THIRD SCHEDULE\n1. E-commerce entities (>=2 crore users): 3 years retention.\n2. Online gaming (>=50 lakh users): 3 years retention."
        session.add(
            Section(
                id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE",
                document_id="DPDP_RULES_2025",
                provision_type="schedule",
                provision_number="THIRD SCHEDULE",
                heading=None,
                full_text=full_body,
                hierarchy_path="THIRD SCHEDULE",
                page_start=35,
                page_end=36,
                parse_status="parsed",
                parse_confidence=0.9,
                text_hash="h3" * 32,
            )
        )
        session.commit()

        candidates = [
            FusedCandidate(
                candidate_id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE_C01",
                chunk_id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE_C01",
                section_id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE",
                document_id="DPDP_RULES_2025",
                document_title="DPDP Rules, 2025",
                provision_type="schedule",
                provision_number="THIRD SCHEDULE",
                heading=None,
                text="THIRD SCHEDULE",
                page_start=35,
                page_end=35,
                official_url="https://www.meity.gov.in",
                granularity="chunk",
                rrf_score=0.05,
                fused_rank=1,
            ),
            FusedCandidate(
                candidate_id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE_C03",
                chunk_id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE_C03",
                section_id="DPDP_RULES_2025_SCHTHIRD_SCHEDULE",
                document_id="DPDP_RULES_2025",
                document_title="DPDP Rules, 2025",
                provision_type="schedule",
                provision_number="THIRD SCHEDULE",
                heading=None,
                text="3 years retention.",
                page_start=36,
                page_end=36,
                official_url="https://www.meity.gov.in",
                granularity="chunk",
                rrf_score=0.03,
                fused_rank=2,
            ),
        ]
        passages = _fused_to_llm_passages(session, candidates)
        assert len(passages) == 1
        assert "E-commerce entities" in passages[0].text
        assert passages[0].page_start == 35
        assert passages[0].page_end == 36
