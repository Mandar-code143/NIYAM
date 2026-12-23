from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT
from app.database.models import EvaluationRun

DEFAULT_EVALUATIONS_DIR = PROJECT_ROOT / "reports" / "evaluations"
_SAFE_RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,79}$")


def validate_run_id(run_id: str) -> str:
    cleaned = run_id.strip()
    if not _SAFE_RUN_ID_RE.match(cleaned):
        raise ValueError(
            "Invalid evaluation run_id. Only alphanumeric characters, hyphens, and underscores (3-80 chars) are allowed."
        )
    return cleaned


class EvaluationStore:
    """Persist and retrieve reproducible JSON evaluation reports indexed in SQLite."""

    def __init__(self, reports_dir: Path = DEFAULT_EVALUATIONS_DIR) -> None:
        self.reports_dir = reports_dir.resolve()

    def _report_file(self, run_id: str) -> Path:
        safe_id = validate_run_id(run_id)
        candidate = (self.reports_dir / f"{safe_id}.json").resolve()
        if candidate.parent != self.reports_dir:
            raise ValueError("Resolved evaluation path escapes reports directory")
        return candidate

    def save_run(self, session: Session, report: dict[str, Any]) -> Path:
        run_id = validate_run_id(str(report["run_id"]))
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        target = self._report_file(run_id)
        if target.exists():
            raise FileExistsError(f"Evaluation run '{run_id}' already exists; never overwrite historical runs.")

        tmp_path = target.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        tmp_path.replace(target)

        rel_path = str(target)
        try:
            rel_path = str(target.relative_to(PROJECT_ROOT)).replace("\\", "/")
        except ValueError:
            pass

        row = EvaluationRun(
            run_id=run_id,
            dataset_id=str(report["dataset_id"]),
            dataset_version=str(report["dataset_version"]),
            dataset_sha256=str(report["dataset_sha256"]),
            corpus_hash=str(report["corpus_hash"]),
            mode=str(report["mode"]),
            status=str(report["status"]),
            total_cases=int(report["total_cases"]),
            passed_cases=int(report["passed_cases"]),
            failed_cases=int(report["failed_cases"]),
            skipped_cases=int(report["skipped_cases"]),
            error_cases=int(report["error_cases"]),
            report_path=rel_path,
            started_at=str(report["started_at"]),
            completed_at=str(report["completed_at"]),
            triggered_by_user_id=report.get("triggered_by_user_id"),
            provider=report.get("provider"),
            model_name=report.get("model_name") or report.get("gemini_model"),
        )
        session.add(row)
        session.commit()
        return target

    def list_runs(self, session: Session, limit: int = 30, offset: int = 0) -> list[dict[str, Any]]:
        rows = session.scalars(
            select(EvaluationRun)
            .order_by(EvaluationRun.completed_at.desc(), EvaluationRun.run_id.desc())
            .offset(offset)
            .limit(limit)
        ).all()
        summaries: list[dict[str, Any]] = []
        for row in rows:
            summary: dict[str, Any] = {
                "run_id": row.run_id,
                "dataset_id": row.dataset_id,
                "dataset_version": row.dataset_version,
                "dataset_sha256": row.dataset_sha256,
                "corpus_hash": row.corpus_hash,
                "mode": row.mode,
                "status": row.status,
                "total_cases": row.total_cases,
                "passed_cases": row.passed_cases,
                "failed_cases": row.failed_cases,
                "skipped_cases": row.skipped_cases,
                "error_cases": row.error_cases,
                "report_path": row.report_path,
                "started_at": row.started_at,
                "completed_at": row.completed_at,
                "aggregate_metrics": None,
            }
            try:
                report = self.load_run(row.run_id)
                summary["aggregate_metrics"] = report.get("aggregate_metrics")
                summary["embedding_model"] = report.get("embedding_model")
                summary["gemini_model"] = report.get("gemini_model")
            except (FileNotFoundError, ValueError, json.JSONDecodeError):
                pass
            summaries.append(summary)
        return summaries

    def load_run(self, run_id: str) -> dict[str, Any]:
        target = self._report_file(run_id)
        if not target.exists():
            raise FileNotFoundError(f"Evaluation report '{run_id}' not found")
        payload = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Invalid evaluation report structure in '{run_id}'")
        return payload

    def export_csv(self, run_id: str) -> str:
        report = self.load_run(run_id)
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "run_id",
                "case_id",
                "category",
                "difficulty",
                "expected_answerable",
                "actual_answerable",
                "expected_refusal_reason",
                "actual_refusal_reason",
                "expected_primary_ids",
                "retrieved_primary_ids",
                "missed_primary_ids",
                "primary_recall_at_5",
                "primary_recall_at_8",
                "mrr",
                "valid_citation_count",
                "valid_relevant_citation_count",
                "invalid_citation_count",
                "unsupported_claim_count",
                "execution_status",
                "outcome",
                "elapsed_ms",
            ]
        )
        for case in report.get("cases", []):
            rm = case.get("retrieval_metrics") or {}
            cm = case.get("citation_metrics") or {}
            writer.writerow(
                [
                    report.get("run_id"),
                    case.get("case_id"),
                    case.get("category"),
                    case.get("difficulty"),
                    case.get("expected_answerable"),
                    case.get("actual_answerable"),
                    case.get("expected_refusal_reason") or "",
                    case.get("actual_refusal_reason") or "",
                    "|".join(case.get("expected_primary_section_ids") or []),
                    "|".join(rm.get("primary_provisions_retrieved") or []),
                    "|".join(rm.get("primary_provisions_missed") or []),
                    rm.get("primary_recall_at_5", ""),
                    rm.get("primary_recall_at_8", ""),
                    rm.get("mrr", ""),
                    cm.get("valid_citation_count", ""),
                    cm.get("valid_relevant_citation_count", ""),
                    cm.get("invalid_citation_count", ""),
                    cm.get("unsupported_claim_count", ""),
                    case.get("execution_status"),
                    case.get("outcome"),
                    case.get("elapsed_ms", ""),
                ]
            )
        return buf.getvalue()


def compare_evaluation_runs(baseline: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    warnings: list[str] = []
    if baseline.get("dataset_id") != candidate.get("dataset_id"):
        warnings.append(
            f"Dataset ID differs ({baseline.get('dataset_id')} vs {candidate.get('dataset_id')})."
        )
    if baseline.get("dataset_version") != candidate.get("dataset_version"):
        warnings.append(
            f"Dataset version differs ({baseline.get('dataset_version')} vs {candidate.get('dataset_version')})."
        )
    if baseline.get("corpus_hash") != candidate.get("corpus_hash"):
        warnings.append("Corpus hash differs between runs; results reflect different ingested content.")
    if baseline.get("mode") != candidate.get("mode"):
        warnings.append(f"Run modes differ ({baseline.get('mode')} vs {candidate.get('mode')}).")
    if bool(baseline.get("run_llm")) != bool(candidate.get("run_llm")):
        warnings.append("One run used LLM generation while the other was retrieval-only.")

    base_metrics = baseline.get("aggregate_metrics") or {}
    cand_metrics = candidate.get("aggregate_metrics") or {}
    if base_metrics.get("metric_schema_version") != cand_metrics.get("metric_schema_version"):
        warnings.append("Metric schema versions differ between runs.")

    comparable = len(warnings) == 0

    metric_keys = [
        "primary_recall_at_5",
        "primary_recall_at_8",
        "primary_hit_rate_at_8",
        "full_primary_recall_rate_at_8",
        "mrr",
        "ndcg_at_5",
        "exact_identifier_success_rate",
        "answerability_accuracy",
        "correct_refusal_rate",
        "false_refusal_rate",
        "false_answer_rate",
        "citation_existence_rate",
        "citation_relevance_precision",
        "citation_primary_recall",
        "overall_citation_accuracy",
        "unsupported_claim_rate",
    ]
    deltas: dict[str, float | None] = {}
    for key in metric_keys:
        v_base = base_metrics.get(key)
        v_cand = cand_metrics.get(key)
        if isinstance(v_base, (int, float)) and isinstance(v_cand, (int, float)):
            deltas[key] = round(float(v_cand) - float(v_base), 4)
        else:
            deltas[key] = None

    return {
        "baseline_run_id": baseline.get("run_id"),
        "candidate_run_id": candidate.get("run_id"),
        "comparable": comparable,
        "warnings": warnings,
        "deltas": deltas,
    }
