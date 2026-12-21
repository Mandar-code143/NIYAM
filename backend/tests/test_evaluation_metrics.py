from __future__ import annotations

from app.services.evaluation.metric_calculator import (
    compute_aggregate_metrics,
    compute_case_citation_metrics,
    compute_case_retrieval_metrics,
)


def test_multi_section_primary_recall_requires_all_primary_provisions() -> None:
    metrics = compute_case_retrieval_metrics(
        ranked_section_ids=["DPDP_RULES_2025_R6", "SPDI_RULES_2011_R8", "IT_ACT_2000_S87"],
        expected_primary_ids=["DPDP_ACT_2023_S8", "DPDP_RULES_2025_R6"],
        accepted_secondary_ids=["SPDI_RULES_2011_R8"],
    )
    assert metrics["primary_recall_at_5"] == 0.5
    assert metrics["primary_recall_at_8"] == 0.5
    assert metrics["primary_hit_at_8"] is True
    assert metrics["all_primary_retrieved_at_8"] is False
    assert metrics["primary_provisions_retrieved"] == ["DPDP_RULES_2025_R6"]
    assert metrics["primary_provisions_missed"] == ["DPDP_ACT_2023_S8"]
    assert metrics["secondary_provisions_retrieved"] == ["SPDI_RULES_2011_R8"]
    assert metrics["mrr"] == 1.0


def test_citation_metrics_distinguish_existence_from_relevance() -> None:
    # Returned citation exists in SQLite (valid=1), zero invalid citations, yet misses primary expected section.
    cm = compute_case_citation_metrics(
        expected_answerable=True,
        actual_answerable=True,
        expected_primary_ids=["IT_ACT_2000_S43A"],
        accepted_secondary_ids=["SPDI_RULES_2011_R3"],
        verified_citations=[
            {
                "section_id": "SPDI_RULES_2011_R8",
                "document_id": "SPDI_RULES_2011",
                "page_start": 5,
                "page_end": 5,
            }
        ],
        rejected_citations=[{"section_id": "FAKE_S999"}],
        claims=[{"text": "Claim", "citation_ids": [], "supported": False}],
    )
    assert cm["valid_citation_count"] == 1
    assert cm["invalid_citation_count"] == 1
    assert cm["citation_existence_rate"] == 0.5
    assert cm["primary_citation_precision"] == 0.0
    assert cm["primary_citation_recall"] == 0.0
    assert cm["unsupported_claim_count"] == 1


def test_aggregate_metrics_separates_refusals_and_execution_errors() -> None:
    cases = [
        {
            "case_id": "C1",
            "category": "exact_identifier",
            "expected_answerable": True,
            "actual_answerable": True,
            "expected_refusal_reason": None,
            "actual_refusal_reason": None,
            "retrieval_metrics": {
                "primary_recall_at_5": 1.0,
                "primary_recall_at_8": 1.0,
                "primary_hit_at_8": True,
                "all_primary_retrieved_at_8": True,
                "mrr": 1.0,
                "ndcg_at_5": 1.0,
            },
            "citation_metrics": None,
            "execution_status": "completed",
        },
        {
            "case_id": "C2",
            "category": "ambiguous_provision",
            "expected_answerable": False,
            "actual_answerable": False,
            "expected_refusal_reason": "ambiguous_provision",
            "actual_refusal_reason": "ambiguous_provision",
            "expected_closest_section_ids": ["IT_ACT_2000_S8", "DPDP_ACT_2023_S8"],
            "closest_sections": [{"section_id": "IT_ACT_2000_S8"}],
            "retrieval_metrics": None,
            "citation_metrics": None,
            "execution_status": "completed",
        },
        {
            "case_id": "C3",
            "category": "conceptual_paraphrase",
            "expected_answerable": True,
            "actual_answerable": None,
            "expected_refusal_reason": None,
            "actual_refusal_reason": "generation_error",
            "retrieval_metrics": None,
            "citation_metrics": None,
            "execution_status": "error",
        },
    ]
    agg = compute_aggregate_metrics(cases)
    assert agg["executed_cases"] == 2
    assert agg["error_cases"] == 1
    assert agg["expected_answerable_cases"] == 1
    assert agg["expected_refusal_cases"] == 1
    assert agg["primary_recall_at_5"] == 1.0
    assert agg["correct_refusal_rate"] == 1.0
    assert agg["false_refusal_rate"] == 0.0
    assert agg["false_answer_rate"] == 0.0
    assert agg["closest_section_recall"] == 0.5
