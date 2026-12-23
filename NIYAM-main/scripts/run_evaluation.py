from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.database import SessionLocal, init_database  # noqa: E402
from app.services.evaluation.evaluation_runner import evaluation_coordinator  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Run reproducible Day 3 40-question NIYAM evaluation.")
    parser.add_argument(
        "--mode",
        choices=["retrieval-only", "full-answer", "selected-cases", "retrieval_only", "full_answer", "selected_cases"],
        default="retrieval-only",
        help="Evaluation execution mode (defaults to retrieval-only without calling Gemini).",
    )
    parser.add_argument(
        "--cases",
        type=str,
        default=None,
        help="Comma-separated dataset case IDs when using --mode selected-cases (e.g. D3-001,D3-025,D3-040).",
    )
    parser.add_argument(
        "--include-llm",
        action="store_true",
        help="Also execute Gemini answer generation for selected-cases mode.",
    )
    parser.add_argument(
        "--no-semantic",
        action="store_true",
        help="Disable semantic ChromaDB vector channel (lexical/exact degraded test).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print complete JSON report to stdout.",
    )
    parser.add_argument(
        "--delay-seconds",
        type=float,
        default=None,
        help="Optional pause between LLM evaluation calls (defaults to 4.5s in full-answer mode to avoid free-tier RPM throttling).",
    )
    args = parser.parse_args()

    mode_normalized = args.mode.replace("-", "_")
    delay_sec = (
        args.delay_seconds
        if args.delay_seconds is not None
        else (4.5 if mode_normalized == "full_answer" else 0.0)
    )
    case_ids = (
        [c.strip() for c in args.cases.split(",") if c.strip()]
        if args.cases
        else None
    )

    init_database()
    with SessionLocal() as session:
        report = evaluation_coordinator.execute_and_persist(
            session=session,
            mode=mode_normalized,
            case_ids=case_ids,
            include_llm=args.include_llm,
            enable_semantic=not args.no_semantic,
            inter_case_delay_seconds=max(0.0, float(delay_sec)),
        )

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        agg = report["aggregate_metrics"]
        print(f"\nNIYAM Day 4 Evaluation Report — {report['run_id']}")
        print("=" * 72)
        print(f"Dataset    : {report['dataset_id']} v{report['dataset_version']} (sha={report['dataset_sha256'][:12]})")
        print(f"Mode/Status: {report['mode']} | {report['status']} | corpus_hash={report['corpus_hash'][:12]}")
        print(
            f"Counts     : total={report['total_cases']}, passed={report['passed_cases']}, "
            f"failed={report['failed_cases']}, errors={report['error_cases']}, skipped={report['skipped_cases']}"
        )
        print(
            f"Retrieval  : R@5={agg['primary_recall_at_5']}, R@8={agg['primary_recall_at_8']}, "
            f"MRR={agg['mrr']}, nDCG@5={agg['ndcg_at_5']}, exact_id={agg['exact_identifier_success_rate']}"
        )
        print(
            f"Refusal    : ans_acc={agg['answerability_accuracy']}, correct_refusal={agg['correct_refusal_rate']}, "
            f"false_refusal={agg['false_refusal_rate']}, false_ans={agg['false_answer_rate']}"
        )
        if agg.get("citation_existence_rate") is not None:
            print(
                f"Citations  : existence={agg['citation_existence_rate']}, rel_prec={agg['citation_relevance_precision']}, "
                f"prim_rec={agg['citation_primary_recall']}, invalid={agg['invalid_citation_count']}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
