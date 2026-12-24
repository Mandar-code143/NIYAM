from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import time
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import DEFAULT_EVAL_FIXTURE_PATH, PROJECT_ROOT, Settings, get_settings
from app.database.models import Chunk
from app.services.generation.gemini_service import LLMGenerator
from app.services.generation.llm_provider import validate_llm_configuration
from app.services.matters.matter_service import get_accessible_document_ids
from app.services.refusal_service import (
    REFUSAL_OUT_OF_SCOPE,
    assess_evidence_sufficiency,
    screen_query_scope,
)
from app.services.research_pipeline import run_research_query
from app.services.retrieval.embedding_service import EmbeddingService, get_embedding_service
from app.services.retrieval.hybrid_retriever import hybrid_retrieve
from app.services.retrieval.vector_index_manager import _compute_corpus_hash
from app.services.retrieval.vector_store import VectorStore
from app.services.evaluation.metric_calculator import (
    compute_aggregate_metrics,
    compute_case_citation_metrics,
    compute_case_retrieval_metrics,
    dedupe_section_ids,
)

DEFAULT_EVAL_FIXTURE = DEFAULT_EVAL_FIXTURE_PATH
VALID_EVALUATION_MODES = {"retrieval_only", "full_answer", "selected_cases"}
DATASET_RECOVERY_HINT = (
    "Run '.\\.venv\\Scripts\\python.exe scripts\\bootstrap_evaluation_data.py' "
    "to download and verify the runtime 40-question evaluation dataset."
)


def resolve_eval_fixture_path(
    fixture_path: Path | None = None,
    settings: Settings | None = None,
) -> Path:
    """Single central resolver for the evaluation dataset path across API, runner, and CLI."""
    if fixture_path is not None:
        return Path(fixture_path)
    cfg = settings or get_settings()
    return Path(cfg.eval_fixture_path)


def _get_git_commit_sha() -> str | None:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        return out or None
    except Exception:
        return None


def load_evaluation_fixture(
    fixture_path: Path | None = None,
    *,
    settings: Settings | None = None,
) -> tuple[dict[str, Any], str]:
    target = resolve_eval_fixture_path(fixture_path, settings=settings)
    if not target.is_file():
        raise FileNotFoundError(
            f"Evaluation dataset not found at '{target}'. {DATASET_RECOVERY_HINT}"
        )
    try:
        raw_bytes = target.read_bytes()
        dataset_sha = hashlib.sha256(raw_bytes).hexdigest()
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(
            f"Evaluation dataset at '{target}' could not be parsed as valid UTF-8 JSON: {exc}. {DATASET_RECOVERY_HINT}"
        ) from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("cases"), list):
        raise ValueError(
            f"Invalid evaluation dataset structure in '{target}'. {DATASET_RECOVERY_HINT}"
        )
    return payload, dataset_sha


def _serialize_fused_evidence(candidates) -> list[dict[str, Any]]:
    serialized: list[dict[str, Any]] = []
    for c in candidates:
        serialized.append(
            {
                "section_id": c.section_id,
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "provision_number": c.provision_number,
                "heading": c.heading,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "rrf_score": c.rrf_score,
                "fused_rank": c.fused_rank,
                "contributing_channels": list(c.contributing_channels),
                "channel_ranks": dict(c.channel_ranks),
            }
        )
    return serialized


def evaluate_single_case(
    *,
    session: Session,
    case: dict[str, Any],
    run_full_answer: bool,
    enable_semantic: bool,
    embedding_service: EmbeddingService | None,
    vector_store: VectorStore | None,
    llm_service: LLMGenerator | None,
    settings: Settings,
    corpus_doc_ids: set[str] | None = None,
) -> dict[str, Any]:
    cid = str(case["id"])
    question = str(case["question"])
    category = str(case["category"])
    difficulty = str(case["difficulty"])
    expected_answerable = bool(case["expected_answerable"])
    expected_refusal_reason = case.get("expected_refusal_reason")
    expected_primary = list(case.get("expected_primary_section_ids") or [])
    accepted_secondary = list(case.get("accepted_secondary_section_ids") or [])
    expected_closest = list(case.get("expected_closest_section_ids") or [])

    t0 = time.perf_counter()
    try:
        # Execute hybrid retrieval first so full channel/RRF trace is always recorded cleanly.
        in_scope, scope_msg = screen_query_scope(question)
        retrieval = hybrid_retrieve(
            session=session,
            query=question,
            allowed_document_ids=corpus_doc_ids,
            limit=settings.max_retrieval_results,
            enable_semantic=enable_semantic,
            embedding_service=embedding_service,
            vector_store=vector_store,
            settings=settings,
        )
        ranked_sections = dedupe_section_ids([c.section_id for c in retrieval.final_evidence])
        retrieval_metrics = (
            compute_case_retrieval_metrics(
                ranked_section_ids=ranked_sections,
                expected_primary_ids=expected_primary,
                accepted_secondary_ids=accepted_secondary,
            )
            if expected_answerable
            else None
        )
        retrieved_evidence = _serialize_fused_evidence(retrieval.final_evidence)

        if not run_full_answer:
            if not in_scope:
                actual_answerable = False
                actual_refusal_reason = REFUSAL_OUT_OF_SCOPE
                actual_answer = scope_msg or "Outside statutory scope."
                closest_serialized: list[dict[str, Any]] = []
            else:
                assessment = assess_evidence_sufficiency(question, retrieval, settings=settings)
                actual_answerable = assessment.sufficient
                actual_refusal_reason = assessment.refusal_reason
                actual_answer = (
                    "Retrieval evidence sufficient for generation (retrieval-only evaluation)."
                    if assessment.sufficient
                    else (assessment.refusal_message or "")
                )
                closest_serialized = [
                    {
                        "section_id": cs.section_id,
                        "document_id": cs.document_id,
                        "provision_number": cs.provision_number,
                        "heading": cs.heading,
                        "match_channels": list(cs.match_channels),
                        "reason": cs.reason,
                        "suggestion_only": True,
                    }
                    for cs in assessment.closest_sections
                ]

            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            passed = _evaluate_case_outcome(
                expected_answerable=expected_answerable,
                actual_answerable=actual_answerable,
                expected_refusal_reason=expected_refusal_reason,
                actual_refusal_reason=actual_refusal_reason,
                retrieval_metrics=retrieval_metrics,
                citation_metrics=None,
            )
            return {
                "case_id": cid,
                "category": category,
                "difficulty": difficulty,
                "question": question,
                "expected_answerable": expected_answerable,
                "actual_answerable": actual_answerable,
                "expected_refusal_reason": expected_refusal_reason,
                "actual_refusal_reason": actual_refusal_reason,
                "expected_primary_section_ids": expected_primary,
                "accepted_secondary_section_ids": accepted_secondary,
                "expected_closest_section_ids": expected_closest,
                "retrieved_evidence": retrieved_evidence,
                "retrieval_diagnostics": retrieval.to_diagnostics_dict(),
                "retrieval_metrics": retrieval_metrics,
                "actual_answer": actual_answer,
                "verified_citations": [],
                "rejected_citations": [],
                "claims": [],
                "closest_sections": closest_serialized,
                "citation_metrics": None,
                "manual_review": {"status": "not_reviewed", "notes": ""},
                "execution_status": "completed",
                "outcome": "passed" if passed else "failed",
                "error": None,
                "elapsed_ms": elapsed_ms,
            }

        # Full answer evaluation mode via existing research pipeline (isolated: persist_answer=False)
        response = run_research_query(
            session=session,
            question=question,
            thread_id=None,
            persist_answer=False,
            enable_semantic=enable_semantic,
            llm_service=llm_service,
            embedding_service=embedding_service,
            vector_store=vector_store,
            settings=settings,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        proc_status = str(response.processing.get("status") or "")

        if proc_status in {"generation_error", "llm_not_configured"}:
            return {
                "case_id": cid,
                "category": category,
                "difficulty": difficulty,
                "question": question,
                "expected_answerable": expected_answerable,
                "actual_answerable": None,
                "expected_refusal_reason": expected_refusal_reason,
                "actual_refusal_reason": proc_status,
                "expected_primary_section_ids": expected_primary,
                "accepted_secondary_section_ids": accepted_secondary,
                "expected_closest_section_ids": expected_closest,
                "retrieved_evidence": retrieved_evidence,
                "retrieval_diagnostics": response.retrieval,
                "retrieval_metrics": retrieval_metrics,
                "actual_answer": response.answer,
                "verified_citations": [],
                "rejected_citations": [],
                "claims": [],
                "closest_sections": [cs.model_dump() for cs in response.closest_sections],
                "citation_metrics": None,
                "manual_review": {"status": "execution_error", "notes": ""},
                "execution_status": "error",
                "outcome": "error",
                "error": response.refusal_reason or response.answer,
                "elapsed_ms": elapsed_ms,
            }

        verified_cits = [c.model_dump() for c in response.citations]
        rejected_cits = list(response.processing.get("rejected_citations") or [])
        claims_list = [cl.model_dump() for cl in response.claims]
        closest_list = [cs.model_dump() for cs in response.closest_sections]
        cit_metrics = compute_case_citation_metrics(
            expected_answerable=expected_answerable,
            actual_answerable=response.answerable,
            expected_primary_ids=expected_primary,
            accepted_secondary_ids=accepted_secondary,
            verified_citations=verified_cits,
            rejected_citations=rejected_cits,
            claims=claims_list,
        )
        passed = _evaluate_case_outcome(
            expected_answerable=expected_answerable,
            actual_answerable=response.answerable,
            expected_refusal_reason=expected_refusal_reason,
            actual_refusal_reason=response.refusal_reason,
            retrieval_metrics=retrieval_metrics,
            citation_metrics=cit_metrics,
        )
        return {
            "case_id": cid,
            "category": category,
            "difficulty": difficulty,
            "question": question,
            "expected_answerable": expected_answerable,
            "actual_answerable": response.answerable,
            "expected_refusal_reason": expected_refusal_reason,
            "actual_refusal_reason": response.refusal_reason,
            "expected_primary_section_ids": expected_primary,
            "accepted_secondary_section_ids": accepted_secondary,
            "expected_closest_section_ids": expected_closest,
            "retrieved_evidence": retrieved_evidence,
            "retrieval_diagnostics": response.retrieval,
            "retrieval_metrics": retrieval_metrics,
            "actual_answer": response.answer,
            "verified_citations": verified_cits,
            "rejected_citations": rejected_cits,
            "claims": claims_list,
            "closest_sections": closest_list,
            "citation_metrics": cit_metrics,
            "manual_review": {
                "status": "needs_review" if response.answerable else "refusal_recorded",
                "notes": "",
            },
            "execution_status": "completed",
            "outcome": "passed" if passed else "failed",
            "error": None,
            "elapsed_ms": elapsed_ms,
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return {
            "case_id": cid,
            "category": category,
            "difficulty": difficulty,
            "question": question,
            "expected_answerable": expected_answerable,
            "actual_answerable": None,
            "expected_refusal_reason": expected_refusal_reason,
            "actual_refusal_reason": None,
            "expected_primary_section_ids": expected_primary,
            "accepted_secondary_section_ids": accepted_secondary,
            "expected_closest_section_ids": expected_closest,
            "retrieved_evidence": [],
            "retrieval_diagnostics": {},
            "retrieval_metrics": None,
            "actual_answer": "",
            "verified_citations": [],
            "rejected_citations": [],
            "claims": [],
            "closest_sections": [],
            "citation_metrics": None,
            "manual_review": {"status": "execution_error", "notes": ""},
            "execution_status": "error",
            "outcome": "error",
            "error": str(exc),
            "elapsed_ms": elapsed_ms,
        }


def _evaluate_case_outcome(
    *,
    expected_answerable: bool,
    actual_answerable: bool,
    expected_refusal_reason: str | None,
    actual_refusal_reason: str | None,
    retrieval_metrics: dict[str, Any] | None,
    citation_metrics: dict[str, Any] | None,
) -> bool:
    if expected_answerable != actual_answerable:
        return False
    if not expected_answerable:
        return actual_refusal_reason == expected_refusal_reason
    if retrieval_metrics is not None and not retrieval_metrics.get("all_primary_retrieved_at_8"):
        return False
    if citation_metrics is not None:
        if citation_metrics.get("invalid_citation_count", 0) > 0:
            return False
        if citation_metrics.get("valid_citation_count", 0) == 0:
            return False
        if citation_metrics.get("relevance_precision", 0.0) <= 0.0:
            return False
    return True


def run_evaluation_suite(
    *,
    session: Session,
    mode: str = "retrieval_only",
    case_ids: list[str] | None = None,
    include_llm: bool = False,
    enable_semantic: bool = True,
    fixture_path: Path | None = None,
    embedding_service: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
    llm_service: LLMGenerator | None = None,
    settings: Settings | None = None,
    triggered_by_user_id: str | None = None,
    inter_case_delay_seconds: float = 0.0,
) -> dict[str, Any]:
    if mode not in VALID_EVALUATION_MODES:
        raise ValueError(f"Unsupported evaluation mode '{mode}'. Choose from {sorted(VALID_EVALUATION_MODES)}.")

    cfg = settings or get_settings()
    resolved_fixture = resolve_eval_fixture_path(fixture_path, settings=cfg)
    payload, dataset_sha = load_evaluation_fixture(resolved_fixture, settings=cfg)
    all_cases: list[dict[str, Any]] = list(payload["cases"])
    case_by_id = {str(c["id"]): c for c in all_cases}

    if mode == "selected_cases":
        if not case_ids:
            raise ValueError("Selected-cases evaluation requires one or more valid case IDs.")
        unknown = [cid for cid in case_ids if cid not in case_by_id]
        if unknown:
            raise ValueError(f"Unknown dataset case IDs: {', '.join(unknown)}")
        target_cases = [case_by_id[cid] for cid in dict.fromkeys(case_ids)]
        run_llm = include_llm
    elif mode == "full_answer":
        target_cases = all_cases
        run_llm = True
    else:
        target_cases = all_cases
        run_llm = False

    started_dt = datetime.now(timezone.utc)
    run_id = f"eval_{started_dt.strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:8]}"

    chunks = list(session.scalars(select(Chunk).order_by(Chunk.id.asc())).all())
    corpus_hash = _compute_corpus_hash(chunks)
    corpus_docs = get_accessible_document_ids(session, None)
    corpus_doc_set = set(corpus_docs) if corpus_docs else None

    emb = embedding_service or (get_embedding_service(cfg) if enable_semantic else None)
    v_store = vector_store or (VectorStore(settings=cfg) if enable_semantic else None)
    if enable_semantic and emb is not None and v_store is not None:
        # Warm embedding model once before per-case timings when Chroma index is available.
        health = v_store.health_check(expected_model=emb.model_name)
        if health.available and health.compatible and health.indexed_count > 0:
            try:
                emb.get_dimension()
            except Exception:
                pass

    results: list[dict[str, Any]] = []
    warnings: list[str] = []
    for idx, case in enumerate(target_cases):
        res = evaluate_single_case(
            session=session,
            case=case,
            run_full_answer=run_llm,
            enable_semantic=enable_semantic,
            embedding_service=emb,
            vector_store=v_store,
            llm_service=llm_service,
            settings=cfg,
            corpus_doc_ids=corpus_doc_set,
        )
        results.append(res)
        if (
            run_llm
            and inter_case_delay_seconds > 0
            and idx + 1 < len(target_cases)
            and bool(case.get("expected_answerable", True))
            and res.get("actual_answerable") is not None
        ):
            time.sleep(inter_case_delay_seconds)

    completed_dt = datetime.now(timezone.utc)
    aggregates = compute_aggregate_metrics(results)

    passed_count = sum(1 for r in results if r["outcome"] == "passed")
    failed_count = sum(1 for r in results if r["outcome"] == "failed")
    error_count = sum(1 for r in results if r["execution_status"] == "error")
    skipped_count = sum(1 for r in results if r["execution_status"] == "skipped")

    if error_count == len(results) and len(results) > 0:
        overall_status = "failed"
    elif error_count > 0 or skipped_count > 0:
        overall_status = "partial"
    else:
        overall_status = "completed"

    if error_count > 0:
        warnings.append(
            f"{error_count} case(s) encountered execution errors (e.g. LLM quota/unavailability) and are excluded from legal pass counts."
        )

    llm_status = validate_llm_configuration(cfg)
    return {
        "run_id": run_id,
        "dataset_id": str(payload.get("dataset_id", "niyam_day3_legal_evaluation")),
        "dataset_version": str(payload.get("dataset_version", "1.0")),
        "dataset_sha256": dataset_sha,
        "corpus_hash": corpus_hash,
        "app_commit_sha": _get_git_commit_sha(),
        "started_at": started_dt.isoformat(),
        "completed_at": completed_dt.isoformat(),
        "mode": mode,
        "run_llm": run_llm,
        "status": overall_status,
        "embedding_model": cfg.embedding_model,
        "provider": llm_status.provider if run_llm else None,
        "model_name": llm_status.model if run_llm else None,
        "gemini_model": llm_status.model if run_llm else None,
        "triggered_by_user_id": triggered_by_user_id,
        "retrieval_config": {
            "rrf_k": cfg.rrf_k,
            "rrf_exact_weight": cfg.rrf_exact_weight,
            "rrf_lexical_weight": cfg.rrf_lexical_weight,
            "rrf_semantic_weight": cfg.rrf_semantic_weight,
            "max_retrieval_results": cfg.max_retrieval_results,
            "min_semantic_similarity_threshold": cfg.min_semantic_similarity_threshold,
            "min_top_lexical_score": cfg.min_top_lexical_score,
            "enable_semantic": enable_semantic,
        },
        "total_cases": len(results),
        "passed_cases": passed_count,
        "failed_cases": failed_count,
        "skipped_cases": skipped_count,
        "error_cases": error_count,
        "aggregate_metrics": aggregates,
        "warnings": warnings,
        "cases": results,
    }
