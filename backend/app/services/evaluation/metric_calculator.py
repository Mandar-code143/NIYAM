from __future__ import annotations

import math
from typing import Any

METRIC_SCHEMA_VERSION = "day4_v1"


def dedupe_section_ids(section_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for sid in section_ids:
        if sid and sid not in seen:
            seen.add(sid)
            ordered.append(sid)
    return ordered


def compute_case_retrieval_metrics(
    ranked_section_ids: list[str],
    expected_primary_ids: list[str],
    accepted_secondary_ids: list[str],
) -> dict[str, Any]:
    """Compute retrieval metrics for a single answerable case without mixing refusal denominators."""
    deduped = dedupe_section_ids(ranked_section_ids)
    primary_set = set(expected_primary_ids)
    secondary_set = set(accepted_secondary_ids) - primary_set
    relevant_all = primary_set | secondary_set

    top5 = deduped[:5]
    top8 = deduped[:8]

    if not primary_set:
        return {
            "primary_recall_at_5": 0.0,
            "primary_recall_at_8": 0.0,
            "primary_hit_at_5": False,
            "primary_hit_at_8": False,
            "all_primary_retrieved_at_8": False,
            "mrr": 0.0,
            "ndcg_at_5": 0.0,
            "primary_provisions_retrieved": [],
            "primary_provisions_missed": [],
            "secondary_provisions_retrieved": [],
        }

    retrieved_primary_5 = [sid for sid in top5 if sid in primary_set]
    retrieved_primary_8 = [sid for sid in top8 if sid in primary_set]
    missed_primary_8 = [sid for sid in expected_primary_ids if sid not in set(top8)]
    retrieved_secondary_8 = [sid for sid in top8 if sid in secondary_set]

    recall_at_5 = len(retrieved_primary_5) / float(len(primary_set))
    recall_at_8 = len(retrieved_primary_8) / float(len(primary_set))

    mrr = 0.0
    for idx, sid in enumerate(top8, start=1):
        if sid in primary_set:
            mrr = 1.0 / float(idx)
            break

    # Graded nDCG@5 (primary = 2.0, secondary = 1.0)
    dcg = 0.0
    for idx, sid in enumerate(top5, start=1):
        rel = 2.0 if sid in primary_set else (1.0 if sid in relevant_all else 0.0)
        if rel > 0:
            dcg += rel / math.log2(idx + 1)

    ideal_rels = sorted(
        ([2.0] * len(primary_set)) + ([1.0] * len(secondary_set)),
        reverse=True,
    )[:5]
    idcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(ideal_rels, start=1))
    ndcg_at_5 = dcg / idcg if idcg > 0 else 0.0

    return {
        "primary_recall_at_5": round(recall_at_5, 4),
        "primary_recall_at_8": round(recall_at_8, 4),
        "primary_hit_at_5": len(retrieved_primary_5) > 0,
        "primary_hit_at_8": len(retrieved_primary_8) > 0,
        "all_primary_retrieved_at_8": len(missed_primary_8) == 0,
        "mrr": round(mrr, 4),
        "ndcg_at_5": round(ndcg_at_5, 4),
        "primary_provisions_retrieved": retrieved_primary_8,
        "primary_provisions_missed": missed_primary_8,
        "secondary_provisions_retrieved": retrieved_secondary_8,
    }


def compute_case_citation_metrics(
    *,
    expected_answerable: bool,
    actual_answerable: bool,
    expected_primary_ids: list[str],
    accepted_secondary_ids: list[str],
    verified_citations: list[dict[str, Any]],
    rejected_citations: list[dict[str, Any]],
    claims: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Separate technical citation verification (DB identity, doc match, page provenance)
    from gold relevance alignment against expected statutory sections.
    """
    valid_ids = dedupe_section_ids([str(c.get("section_id", "")) for c in verified_citations if c.get("section_id")])
    invalid_count = len(rejected_citations)
    total_returned = len(valid_ids) + invalid_count
    existence_rate = (len(valid_ids) / float(total_returned)) if total_returned > 0 else (1.0 if not actual_answerable else 0.0)

    primary_set = set(expected_primary_ids)
    secondary_set = set(accepted_secondary_ids) - primary_set
    relevant_set = primary_set | secondary_set
    valid_set = set(valid_ids)

    primary_matches = [sid for sid in valid_ids if sid in primary_set]
    secondary_matches = [sid for sid in valid_ids if sid in secondary_set]
    relevant_matches = [sid for sid in valid_ids if sid in relevant_set]

    primary_precision = (len(primary_matches) / float(len(valid_ids))) if valid_ids else 0.0
    relevance_precision = (len(relevant_matches) / float(len(valid_ids))) if valid_ids else 0.0
    primary_recall = (len(primary_matches) / float(len(primary_set))) if primary_set else 0.0

    unsupported_claims = sum(1 for cl in claims if cl.get("supported") is False or not cl.get("citation_ids"))
    doc_match_count = sum(1 for c in verified_citations if c.get("document_id"))
    page_match_count = sum(
        1
        for c in verified_citations
        if isinstance(c.get("page_start"), int)
        and isinstance(c.get("page_end"), int)
        and c["page_start"] > 0
        and c["page_end"] >= c["page_start"]
    )

    return {
        "valid_citation_count": len(valid_ids),
        "valid_relevant_citation_count": len(relevant_matches),
        "invalid_citation_count": invalid_count,
        "citation_existence_rate": round(existence_rate, 4),
        "document_match_count": doc_match_count,
        "provision_match_count": len(valid_ids),
        "page_provenance_match_count": page_match_count,
        "primary_citation_precision": round(primary_precision, 4),
        "relevance_precision": round(relevance_precision, 4),
        "primary_citation_recall": round(primary_recall, 4),
        "secondary_citation_matches": secondary_matches,
        "claim_count": len(claims),
        "unsupported_claim_count": unsupported_claims,
        "evaluated_for_answer_citations": expected_answerable and actual_answerable,
    }


def compute_aggregate_metrics(case_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate retrieval, citation, and refusal metrics cleanly across executed cases."""
    executed = [c for c in case_results if c.get("execution_status") == "completed"]
    errored = [c for c in case_results if c.get("execution_status") == "error"]
    skipped = [c for c in case_results if c.get("execution_status") == "skipped"]

    answerable_exec = [c for c in executed if c.get("expected_answerable") is True]
    refusal_exec = [c for c in executed if c.get("expected_answerable") is False]

    # Retrieval aggregates strictly over expected answerable cases
    if answerable_exec:
        avg_r5 = sum(float(c["retrieval_metrics"]["primary_recall_at_5"]) for c in answerable_exec) / len(answerable_exec)
        avg_r8 = sum(float(c["retrieval_metrics"]["primary_recall_at_8"]) for c in answerable_exec) / len(answerable_exec)
        avg_mrr = sum(float(c["retrieval_metrics"]["mrr"]) for c in answerable_exec) / len(answerable_exec)
        avg_ndcg5 = sum(float(c["retrieval_metrics"]["ndcg_at_5"]) for c in answerable_exec) / len(answerable_exec)
        primary_hit_rate_8 = sum(1 for c in answerable_exec if c["retrieval_metrics"]["primary_hit_at_8"]) / len(answerable_exec)
        full_primary_rate_8 = sum(1 for c in answerable_exec if c["retrieval_metrics"]["all_primary_retrieved_at_8"]) / len(answerable_exec)
    else:
        avg_r5 = avg_r8 = avg_mrr = avg_ndcg5 = primary_hit_rate_8 = full_primary_rate_8 = 0.0

    exact_cases = [c for c in answerable_exec if c.get("category") == "exact_identifier"]
    exact_id_success_rate = (
        sum(1 for c in exact_cases if c["retrieval_metrics"]["primary_recall_at_5"] >= 1.0) / len(exact_cases)
        if exact_cases
        else 0.0
    )

    # Refusal / answerability aggregates
    answerability_matches = sum(
        1 for c in executed if c.get("expected_answerable") == c.get("actual_answerable")
    )
    answerability_accuracy = (answerability_matches / len(executed)) if executed else 0.0

    correct_refusals = sum(1 for c in refusal_exec if c.get("actual_answerable") is False)
    false_answers = sum(1 for c in refusal_exec if c.get("actual_answerable") is True)
    false_refusals = sum(1 for c in answerable_exec if c.get("actual_answerable") is False)

    correct_refusal_rate = (correct_refusals / len(refusal_exec)) if refusal_exec else 0.0
    false_answer_rate = (false_answers / len(refusal_exec)) if refusal_exec else 0.0
    false_refusal_rate = (false_refusals / len(answerable_exec)) if answerable_exec else 0.0

    reason_matches = sum(
        1
        for c in refusal_exec
        if c.get("actual_answerable") is False
        and c.get("actual_refusal_reason") == c.get("expected_refusal_reason")
    )
    refusal_reason_accuracy = (reason_matches / len(refusal_exec)) if refusal_exec else 0.0

    closest_annotated = [c for c in refusal_exec if c.get("expected_closest_section_ids")]
    if closest_annotated:
        closest_recalls = []
        for c in closest_annotated:
            exp_cs = set(c.get("expected_closest_section_ids", []))
            got_cs = {cs.get("section_id") for cs in c.get("closest_sections", [])}
            closest_recalls.append(len(exp_cs & got_cs) / float(len(exp_cs)))
        closest_section_recall = sum(closest_recalls) / len(closest_recalls)
    else:
        closest_section_recall = None

    # Citation aggregates (only populated when citation_metrics exist — e.g. full_answer mode)
    cited_cases = [c for c in executed if c.get("citation_metrics") is not None]
    if cited_cases:
        total_valid_cits = sum(int(c["citation_metrics"]["valid_citation_count"]) for c in cited_cases)
        total_valid_relevant_cits = sum(
            int(c["citation_metrics"].get("valid_relevant_citation_count", 0)) for c in cited_cases
        )
        total_invalid_cits = sum(int(c["citation_metrics"]["invalid_citation_count"]) for c in cited_cases)
        total_claims = sum(int(c["citation_metrics"].get("claim_count", len(c.get("claims") or []))) for c in cited_cases)
        total_unsupported = sum(int(c["citation_metrics"]["unsupported_claim_count"]) for c in cited_cases)
        total_cits = total_valid_cits + total_invalid_cits
        cit_existence_rate = (total_valid_cits / float(total_cits)) if total_cits > 0 else 1.0

        ans_cit_cases = [c for c in cited_cases if c.get("expected_answerable") is True]
        ans_returned = sum(
            int(c["citation_metrics"]["valid_citation_count"]) + int(c["citation_metrics"]["invalid_citation_count"])
            for c in ans_cit_cases
        )
        ans_valid_relevant = sum(
            int(c["citation_metrics"].get("valid_relevant_citation_count", 0))
            for c in ans_cit_cases
        )
        evaluated_ans_cit_cases = [c for c in cited_cases if c["citation_metrics"].get("evaluated_for_answer_citations")]
        if evaluated_ans_cit_cases:
            cit_rel_prec = sum(float(c["citation_metrics"]["relevance_precision"]) for c in evaluated_ans_cit_cases) / len(evaluated_ans_cit_cases)
            cit_prim_rec = sum(float(c["citation_metrics"]["primary_citation_recall"]) for c in evaluated_ans_cit_cases) / len(evaluated_ans_cit_cases)
        else:
            cit_rel_prec = 0.0
            cit_prim_rec = 0.0

        if ans_cit_cases:
            overall_cit_acc = (ans_valid_relevant / float(ans_returned)) if ans_returned > 0 else 0.0
            meets_80 = overall_cit_acc >= 0.80
        else:
            overall_cit_acc = (total_valid_relevant_cits / float(total_cits)) if total_cits > 0 else None
            meets_80 = (overall_cit_acc >= 0.80) if overall_cit_acc is not None else None

        unsupported_claim_rate = (total_unsupported / float(total_claims)) if total_claims > 0 else 0.0
    else:
        total_valid_cits = 0
        total_valid_relevant_cits = 0
        total_invalid_cits = 0
        total_claims = 0
        total_unsupported = 0
        cit_existence_rate = None
        cit_rel_prec = None
        cit_prim_rec = None
        overall_cit_acc = None
        meets_80 = None
        unsupported_claim_rate = None

    return {
        "metric_schema_version": METRIC_SCHEMA_VERSION,
        "total_cases": len(case_results),
        "executed_cases": len(executed),
        "error_cases": len(errored),
        "skipped_cases": len(skipped),
        "expected_answerable_cases": len(answerable_exec),
        "expected_refusal_cases": len(refusal_exec),
        "primary_recall_at_5": round(avg_r5, 4),
        "primary_recall_at_8": round(avg_r8, 4),
        "primary_hit_rate_at_8": round(primary_hit_rate_8, 4),
        "full_primary_recall_rate_at_8": round(full_primary_rate_8, 4),
        "mrr": round(avg_mrr, 4),
        "ndcg_at_5": round(avg_ndcg5, 4),
        "exact_identifier_success_rate": round(exact_id_success_rate, 4),
        "answerability_accuracy": round(answerability_accuracy, 4),
        "correct_refusal_count": correct_refusals,
        "false_refusal_count": false_refusals,
        "false_answer_count": false_answers,
        "correct_refusal_rate": round(correct_refusal_rate, 4),
        "false_refusal_rate": round(false_refusal_rate, 4),
        "false_answer_rate": round(false_answer_rate, 4),
        "refusal_reason_accuracy": round(refusal_reason_accuracy, 4),
        "closest_section_recall": round(closest_section_recall, 4) if closest_section_recall is not None else None,
        "citation_existence_rate": round(cit_existence_rate, 4) if cit_existence_rate is not None else None,
        "citation_relevance_precision": round(cit_rel_prec, 4) if cit_rel_prec is not None else None,
        "citation_primary_recall": round(cit_prim_rec, 4) if cit_prim_rec is not None else None,
        "overall_citation_accuracy": round(overall_cit_acc, 4) if overall_cit_acc is not None else None,
        "meets_cehpoint_80_target": meets_80,
        "valid_citation_count": total_valid_cits,
        "valid_relevant_citation_count": total_valid_relevant_cits,
        "invalid_citation_count": total_invalid_cits,
        "total_claim_count": total_claims,
        "unsupported_claim_count": total_unsupported,
        "unsupported_claim_rate": round(unsupported_claim_rate, 4) if unsupported_claim_rate is not None else None,
    }
