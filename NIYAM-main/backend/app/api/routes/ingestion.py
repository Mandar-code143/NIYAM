from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_administrator
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import (
    IngestionDocumentStatus,
    IngestionRunRequest,
    IngestionRunResponse,
    IngestionStatusResponse,
)
from app.services.ingestion.ingestion_service import coordinator, ingest_all
from app.services.ingestion.source_registry import SOURCE_BY_ID

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


@router.get("/status", response_model=IngestionStatusResponse)
def get_ingestion_status(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> IngestionStatusResponse:
    snapshot = coordinator.get_snapshot(db)
    docs = [IngestionDocumentStatus(**item) for item in snapshot["documents"]]  # type: ignore[arg-type]
    return IngestionStatusResponse(
        running=bool(snapshot["running"]),
        documents=docs,
        updated_at=snapshot["updated_at"],  # type: ignore[arg-type]
    )


@router.post("/run", response_model=IngestionRunResponse)
def run_ingestion(
    payload: IngestionRunRequest | None = None,
    _admin: User = Depends(require_administrator),
    db: Session = Depends(get_db),
) -> IngestionRunResponse:
    req = payload or IngestionRunRequest()
    if req.document_ids is not None:
        unknown = [doc_id for doc_id in req.document_ids if doc_id not in SOURCE_BY_ID]
        if unknown:
            raise HTTPException(
                status_code=400,
                detail={
                    "code": "unknown_document_ids",
                    "message": f"Unknown document IDs: {', '.join(unknown)}",
                },
            )

    started_at = datetime.now(timezone.utc)
    try:
        summaries = ingest_all(
            session=db,
            document_ids=req.document_ids,
            force=req.force,
        )
    except RuntimeError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "ingestion_already_running", "message": str(exc)},
        ) from exc

    completed_at = datetime.now(timezone.utc)
    doc_statuses = [
        IngestionDocumentStatus(
            document_id=item.document_id,
            source_status=item.source_status,
            extraction_status=item.extraction_status,
            parsing_status=item.parsing_status,
            chunking_status=item.chunking_status,
            persistence_status=item.persistence_status,
            source_sha256=item.source_sha256,
            pages_processed=item.pages_processed,
            provisions_parsed=item.provisions_parsed,
            chunks_created=item.chunks_created,
            warnings=item.warnings,
        )
        for item in summaries
    ]
    overall = "completed" if all(s.persistence_status in {"completed", "needs_review"} for s in summaries) else "partial_or_failed"
    return IngestionRunResponse(
        status=overall,
        started_at=started_at,
        completed_at=completed_at,
        documents=doc_statuses,
    )
