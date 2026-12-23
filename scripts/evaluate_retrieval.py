from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.database.database import SessionLocal, init_database
from app.services.refusal_service import assess_evidence_sufficiency
from app.services.retrieval.basic_retriever import retrieve_provisions
from app.services.retrieval.embedding_service import get_embedding_service
from app.services.retrieval.hybrid_retriever import hybrid_retrieve
from app.services.retrieval.vector_store import VectorStore

DEFAULT_FIXTURE = PROJECT_ROOT / "backend" / "tests" / "fixtures" / "day2_retrieval_benchmark.json"
DEFAULT_REPORT = PROJECT_ROOT / "reports" / "day2_retrieval_benchmark.json"


def _dedupe_section_order(section_ids: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for sid in section_ids:
        if sid not in seen:
            seen.add(sid)
            ordered.append(sid)
    return ordered


def _compute_metrics_for_case(
    ranked_sections: list[str],
    primary: list[str],
    secondary: list[str],
    k: int,
) -> dict[str, float]:
    top_k = ranked_sections[:k]
    relevant_all = set(primary) | set(secondary)
    if not relevant_all:
        return {"precision_at_k": 0.0, "recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0}

    hits = sum(1 for sid in top_k if sid in relevant_all)
    precision = hits / float(k)

    primary_set = set(primary)
    recall = (
        sum(1 for sid in top_k if sid in primary_set) / float(len(primary_set))
        if primary_set
        else 0.0
    )

    mrr = 0.0
    for idx, sid in enumerate(top_k, start=1):
        if sid in primary_set:
            mrr = 1.0 / float(idx)
            break
    if mrr == 0.0:
        for idx, sid in enumerate(top_k, start=1):
            if sid in relevant_all:
                mrr = 1.0 / float(idx)
                break

    # Graded nDCG@k: primary = 2, secondary = 1
    dcg = 0.0
    for idx, sid in enumerate(top_k, start=1):
        rel = 2.0 if sid in primary_set else (1.0 if sid in relevant_all else 0.0)
        if rel > 0:
            dcg += rel / math.log2(idx + 1)

    ideal_rels = sorted(([2.0] * len(primary_set)) + ([1.0] * len(set(secondary) - primary_set)), reverse=True)[:k]
    idcg = sum(rel / math.log2(idx + 1) for idx, rel in enumerate(ideal_rels, start=1))
    ndcg = dcg / idcg if idcg > 0 else 0.0

    return {
        "precision_at_k": round(precision, 4),
        "recall_at_k": round(recall, 4),
        "mrr": round(mrr, 4),
        "ndcg_at_k": round(ndcg, 4),
    }


def evaluate_benchmark(
    fixture_path: Path = DEFAULT_FIXTURE,
    output_path: Path = DEFAULT_REPORT,
    top_k: int = 5,
) -> dict[str, object]:
    cfg = get_settings()
    data = json.loads(fixture_path.read_text(encoding="utf-8"))
    cases = data.get("cases", [])

    init_database()
    emb_svc = get_embedding_service(cfg)
    v_store = VectorStore(settings=cfg)
    # Warm model outside per-query latency measurements
    emb_svc.get_dimension()
    emb_info = emb_svc.get_info()
    manifest = v_store.read_manifest() or {}

    answerable_cases = [c for c in cases if not c.get("should_refuse")]
    refusal_cases = [c for c in cases if c.get("should_refuse")]

    strategy_totals: dict[str, dict[str, list[float]]] = {
        "baseline_lexical": {"p": [], "r": [], "mrr": [], "ndcg": [], "ms": []},
        "semantic_only": {"p": [], "r": [], "mrr": [], "ndcg": [], "ms": []},
        "hybrid_rrf": {"p": [], "r": [], "mrr": [], "ndcg": [], "ms": []},
    }
    exact_id_hits = {"baseline_lexical": 0, "semantic_only": 0, "hybrid_rrf": 0}
    exact_id_total = sum(1 for c in answerable_cases if c.get("category") == "exact_identifier")

    refusal_tp = 0
    refusal_fp = 0
    false_answers_on_refusal_cases = 0

    per_query_results: list[dict[str, object]] = []
    failures: list[dict[str, object]] = []

    with SessionLocal() as session:
        for case in cases:
            qid = case["id"]
            query = case["query"]
            doc_filter = case.get("document_id")
            primary = list(case.get("expected_section_ids", []))
            secondary = list(case.get("secondary_section_ids", []))
            should_refuse = bool(case.get("should_refuse", False))

            # 1. Baseline Day 1 retriever
            t0 = time.perf_counter()
            base_res = retrieve_provisions(session, query, document_id=doc_filter, limit=cfg.max_retrieval_results)
            base_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            base_secs = _dedupe_section_order([p.section_id for p in base_res.passages])

            # 2. Semantic-only retriever
            t1 = time.perf_counter()
            q_vec = emb_svc.encode_query(query)
            sem_hits = v_store.query(
                q_vec,
                limit=cfg.retrieval_candidates_per_channel,
                filters={"document_id": doc_filter} if doc_filter else None,
            )
            sem_ms = round((time.perf_counter() - t1) * 1000.0, 2)
            sem_secs = _dedupe_section_order([h.section_id for h in sem_hits])

            # 3. Hybrid RRF
            t2 = time.perf_counter()
            hyb_res = hybrid_retrieve(
                session=session,
                query=query,
                document_id=doc_filter,
                limit=cfg.max_retrieval_results,
                embedding_service=emb_svc,
                vector_store=v_store,
                settings=cfg,
            )
            hyb_ms = round((time.perf_counter() - t2) * 1000.0, 2)
            hyb_secs = _dedupe_section_order([c.section_id for c in hyb_res.final_evidence])

            assessment = assess_evidence_sufficiency(query, hyb_res, settings=cfg)
            hybrid_refused = not assessment.sufficient

            if should_refuse:
                if hybrid_refused:
                    refusal_tp += 1
                else:
                    false_answers_on_refusal_cases += 1
                    failures.append(
                        {
                            "id": qid,
                            "type": "missed_refusal",
                            "query": query,
                            "retrieved_top": hyb_secs[:3],
                        }
                    )
            else:
                if hybrid_refused:
                    refusal_fp += 1
                    failures.append(
                        {
                            "id": qid,
                            "type": "false_refusal",
                            "query": query,
                            "refusal_reason": assessment.refusal_reason,
                        }
                    )

                for strat_name, secs, ms in [
                    ("baseline_lexical", base_secs, base_ms),
                    ("semantic_only", sem_secs, sem_ms),
                    ("hybrid_rrf", hyb_secs, hyb_ms),
                ]:
                    m = _compute_metrics_for_case(secs, primary, secondary, k=top_k)
                    strategy_totals[strat_name]["p"].append(m["precision_at_k"])
                    strategy_totals[strat_name]["r"].append(m["recall_at_k"])
                    strategy_totals[strat_name]["mrr"].append(m["mrr"])
                    strategy_totals[strat_name]["ndcg"].append(m["ndcg_at_k"])
                    strategy_totals[strat_name]["ms"].append(ms)
                    if case.get("category") == "exact_identifier" and primary:
                        if all(pid in secs[:top_k] for pid in primary):
                            exact_id_hits[strat_name] += 1

            per_query_results.append(
                {
                    "id": qid,
                    "category": case.get("category"),
                    "query": query,
                    "should_refuse": should_refuse,
                    "hybrid_refused": hybrid_refused,
                    "refusal_reason": assessment.refusal_reason,
                    "expected_primary": primary,
                    "baseline_top_k": base_secs[:top_k],
                    "semantic_top_k": sem_secs[:top_k],
                    "hybrid_top_k": hyb_secs[:top_k],
                    "timings_ms": {
                        "baseline_lexical": base_ms,
                        "semantic_only": sem_ms,
                        "hybrid_rrf": hyb_ms,
                    },
                }
            )

    def _avg(vals: list[float]) -> float:
        return round(sum(vals) / len(vals), 4) if vals else 0.0

    summary_metrics = {}
    for strat_name, buckets in strategy_totals.items():
        summary_metrics[strat_name] = {
            f"precision_at_{top_k}": _avg(buckets["p"]),
            f"recall_at_{top_k}": _avg(buckets["r"]),
            "mrr": _avg(buckets["mrr"]),
            f"ndcg_at_{top_k}": _avg(buckets["ndcg"]),
            "exact_identifier_rate": round(
                exact_id_hits[strat_name] / float(exact_id_total), 4
            )
            if exact_id_total
            else 0.0,
            "avg_latency_ms": _avg(buckets["ms"]),
        }

    refusal_precision = (
        round(refusal_tp / float(refusal_tp + refusal_fp), 4)
        if (refusal_tp + refusal_fp) > 0
        else 0.0
    )
    false_answer_rate = (
        round(false_answers_on_refusal_cases / float(len(refusal_cases)), 4)
        if refusal_cases
        else 0.0
    )

    report: dict[str, object] = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_name": emb_info.model_name,
        "model_revision": emb_info.model_revision,
        "embedding_dimension": emb_info.dimension,
        "index_version": manifest.get("schema_version", "1"),
        "corpus_hash": manifest.get("corpus_hash"),
        "rrf_config": {
            "rrf_k": cfg.rrf_k,
            "exact_weight": cfg.rrf_exact_weight,
            "lexical_weight": cfg.rrf_lexical_weight,
            "semantic_weight": cfg.rrf_semantic_weight,
            "top_k": top_k,
        },
        "query_counts": {
            "total": len(cases),
            "answerable": len(answerable_cases),
            "refusal_expected": len(refusal_cases),
        },
        "metrics": summary_metrics,
        "refusal_metrics": {
            "refusal_true_positives": refusal_tp,
            "refusal_false_positives": refusal_fp,
            "refusal_precision": refusal_precision,
            "false_answer_rate": false_answer_rate,
        },
        "failures": failures,
        "per_query_results": per_query_results,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate NIYAM Day 2 retrieval strategies.")
    parser.add_argument("--k", type=int, default=5, help="Cutoff K for Precision/Recall/nDCG.")
    args = parser.parse_args()
    report = evaluate_benchmark(top_k=args.k)
    print(json.dumps({"metrics": report["metrics"], "refusal_metrics": report["refusal_metrics"], "failures": report["failures"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
