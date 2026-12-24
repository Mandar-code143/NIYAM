from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import (
    EvaluationCompareResponse,
    EvaluationRunListResponse,
    EvaluationRunRequest,
)
from app.services.evaluation.evaluation_runner import evaluation_coordinator
from app.services.evaluation.evaluation_store import EvaluationStore, compare_evaluation_runs
from app.services.evaluation.evaluator import (
    load_evaluation_fixture,
    resolve_eval_fixture_path,
)

# Optional monkeypatch hook for isolated tests; production resolves get_settings().eval_fixture_path.
DEFAULT_EVAL_FIXTURE = None

router = APIRouter(prefix="/evaluation", tags=["evaluation"])


@router.get("/dataset")
def get_evaluation_dataset(_user: User = Depends(get_current_user)) -> dict[str, object]:
    try:
        resolved_path = resolve_eval_fixture_path(DEFAULT_EVAL_FIXTURE)
        payload, dataset_sha = load_evaluation_fixture(resolved_path)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "evaluation_dataset_unavailable", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_evaluation_dataset", "message": str(exc)},
        ) from exc
    cases = [
        {
            "id": str(c["id"]),
            "category": str(c["category"]),
            "difficulty": str(c["difficulty"]),
            "question": str(c["question"]),
            "expected_answerable": bool(c["expected_answerable"]),
            "expected_refusal_reason": c.get("expected_refusal_reason"),
        }
        for c in payload.get("cases", [])
    ]
    return {
        "dataset_id": payload.get("dataset_id"),
        "dataset_version": payload.get("dataset_version"),
        "dataset_sha256": dataset_sha,
        "total_questions": len(cases),
        "cases": cases,
    }


@router.get("/runs", response_model=EvaluationRunListResponse)
def list_evaluation_runs(
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EvaluationRunListResponse:
    store = EvaluationStore()
    runs = store.list_runs(db, limit=limit, offset=offset)
    return EvaluationRunListResponse(runs=runs)  # type: ignore[arg-type]


@router.post("/run")
def start_evaluation_run(
    payload: EvaluationRunRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    req = payload or EvaluationRunRequest()
    try:
        return evaluation_coordinator.execute_and_persist(
            session=db,
            mode=req.mode,
            case_ids=req.case_ids,
            include_llm=req.include_llm,
            enable_semantic=req.enable_semantic,
            fixture_path=resolve_eval_fixture_path(DEFAULT_EVAL_FIXTURE),
            triggered_by_user_id=current_user.id,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "evaluation_already_running", "message": str(exc)},
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "evaluation_dataset_unavailable", "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_evaluation_request", "message": str(exc)},
        ) from exc


@router.get("/compare", response_model=EvaluationCompareResponse)
def compare_runs(
    baseline_run_id: str = Query(..., min_length=3, max_length=80),
    candidate_run_id: str = Query(..., min_length=3, max_length=80),
    _user: User = Depends(get_current_user),
) -> EvaluationCompareResponse:
    store = EvaluationStore()
    try:
        baseline = store.load_run(baseline_run_id)
        candidate = store.load_run(candidate_run_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_run_id", "message": str(exc)},
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "evaluation_run_not_found", "message": str(exc)},
        ) from exc

    comparison = compare_evaluation_runs(baseline, candidate)
    return EvaluationCompareResponse(**comparison)


@router.get("/runs/{run_id}")
def get_evaluation_run(
    run_id: str,
    _user: User = Depends(get_current_user),
) -> dict[str, object]:
    store = EvaluationStore()
    try:
        return store.load_run(run_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_run_id", "message": str(exc)},
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "evaluation_run_not_found", "message": str(exc)},
        ) from exc


@router.get("/runs/{run_id}/export")
def export_evaluation_run(
    run_id: str,
    format: Literal["json", "csv"] = Query(default="json"),
    _user: User = Depends(get_current_user),
) -> Response:
    store = EvaluationStore()
    try:
        if format == "csv":
            content = store.export_csv(run_id)
            return Response(
                content=content,
                media_type="text/csv; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="niyam_{run_id}.csv"'},
            )
        report = store.load_run(run_id)
        import json

        return Response(
            content=json.dumps(report, indent=2) + "\n",
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="niyam_{run_id}.json"'},
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_run_id", "message": str(exc)},
        ) from exc
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "evaluation_run_not_found", "message": str(exc)},
        ) from exc
