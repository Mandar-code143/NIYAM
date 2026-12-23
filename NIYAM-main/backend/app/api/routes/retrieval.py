from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_administrator
from app.database.database import get_db
from app.database.models import User
from app.database.schemas import ReindexRequest, ReindexResponse, RetrievalStatusResponse
from app.services.retrieval.fts_index_manager import sync_fts_indexes
from app.services.retrieval.vector_index_manager import (
    get_retrieval_system_status,
    sync_vector_index,
)

router = APIRouter(prefix="/retrieval", tags=["retrieval"])


@router.get("/status", response_model=RetrievalStatusResponse)
def get_retrieval_status(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RetrievalStatusResponse:
    status = get_retrieval_system_status(db)
    return RetrievalStatusResponse(
        chroma_available=status.chroma_available,
        collection_name=status.collection_name,
        indexed_chunk_count=status.indexed_chunk_count,
        expected_chunk_count=status.expected_chunk_count,
        index_in_sync=status.index_in_sync,
        index_compatible=status.index_compatible,
        embedding_model=status.embedding_model,
        embedding_dimension=status.embedding_dimension,
        model_loaded=status.model_loaded,
        last_index_update=status.last_index_update,
        fts5_available=status.fts5_available,
        fts5_in_sync=status.fts5_in_sync,
        degraded_mode=status.degraded_mode,
        degraded_reasons=status.degraded_reasons,
    )


@router.post("/reindex", response_model=ReindexResponse)
def reindex_retrieval_stores(
    payload: ReindexRequest | None = None,
    _admin: User = Depends(require_administrator),
    db: Session = Depends(get_db),
) -> ReindexResponse:
    req = payload or ReindexRequest()
    sync_fts_indexes(db)
    try:
        report = sync_vector_index(db, force_rebuild=req.force_rebuild)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "reindex_already_running", "message": str(exc)},
        ) from exc

    return ReindexResponse(
        status=report.status,
        collection_name=report.collection_name,
        embedding_model=report.embedding_model,
        embedding_dimension=report.embedding_dimension,
        expected_chunks=report.expected_chunks,
        indexed_chunks=report.indexed_chunks,
        upserted_chunks=report.upserted_chunks,
        deleted_stale_chunks=report.deleted_stale_chunks,
        rebuilt=report.rebuilt,
        corpus_hash=report.corpus_hash,
        elapsed_ms=report.elapsed_ms,
        warnings=report.warnings,
        error=report.error,
    )
