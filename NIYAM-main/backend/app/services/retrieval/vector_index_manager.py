from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import json
import threading
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.config import Settings, get_settings
from app.database.models import Chunk
from app.services.ingestion.chunker import CHUNKER_VERSION
from app.services.retrieval.embedding_service import (
    EmbeddingService,
    EmbeddingServiceError,
    get_embedding_service,
)
from app.services.retrieval.fts_index_manager import get_fts_status
from app.services.retrieval.vector_store import VectorChunkRecord, VectorStore


@dataclass(frozen=True)
class VectorIndexSyncReport:
    status: str  # "completed" | "already_in_sync" | "failed"
    collection_name: str
    embedding_model: str
    embedding_dimension: int | None
    expected_chunks: int
    indexed_chunks: int
    upserted_chunks: int
    deleted_stale_chunks: int
    rebuilt: bool
    corpus_hash: str
    elapsed_ms: float
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


@dataclass(frozen=True)
class RetrievalSystemStatus:
    chroma_available: bool
    collection_name: str
    indexed_chunk_count: int
    expected_chunk_count: int
    index_in_sync: bool
    index_compatible: bool
    embedding_model: str
    embedding_dimension: int | None
    model_loaded: bool
    last_index_update: str | None
    fts5_available: bool
    fts5_in_sync: bool
    degraded_mode: bool
    degraded_reasons: list[str] = field(default_factory=list)


_REINDEX_LOCK = threading.Lock()
_REINDEX_RUNNING = False


def is_reindex_running() -> bool:
    return _REINDEX_RUNNING


def _compute_corpus_hash(chunks: list[Chunk]) -> str:
    digest = hashlib.sha256()
    for ch in sorted(chunks, key=lambda c: c.id):
        digest.update(f"{ch.id}:{ch.text_hash}|".encode("utf-8"))
    return digest.hexdigest()


def _to_vector_records(chunks: list[Chunk], embedding_model: str) -> list[VectorChunkRecord]:
    records: list[VectorChunkRecord] = []
    for ch in chunks:
        sec = ch.section
        chunk_version = CHUNKER_VERSION
        if ch.metadata_json:
            try:
                meta = json.loads(ch.metadata_json)
                if isinstance(meta, dict) and meta.get("chunker_version"):
                    chunk_version = str(meta["chunker_version"])
            except json.JSONDecodeError:
                pass
        records.append(
            VectorChunkRecord(
                chunk_id=ch.id,
                section_id=ch.section_id,
                document_id=ch.document_id,
                provision_number=sec.provision_number if sec else "",
                provision_type=sec.provision_type if sec else "section",
                heading=(sec.heading or "") if sec else "",
                chapter_name=(sec.chapter_name or "") if sec else "",
                chunk_index=ch.chunk_index,
                page_start=ch.page_start,
                page_end=ch.page_end,
                text_hash=ch.text_hash,
                chunk_version=chunk_version,
                embedding_model=embedding_model,
                text=ch.text,
            )
        )
    return records


def sync_vector_index(
    session: Session,
    force_rebuild: bool = False,
    embedding_service: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> VectorIndexSyncReport:
    """Reconcile SQLite chunks into persistent ChromaDB with concurrency protection."""
    global _REINDEX_RUNNING
    with _REINDEX_LOCK:
        if _REINDEX_RUNNING:
            raise RuntimeError("A vector re-indexing run is already in progress")
        _REINDEX_RUNNING = True

    t0 = time.perf_counter()
    cfg = settings or get_settings()
    emb = embedding_service or get_embedding_service(cfg)
    store = vector_store or VectorStore(settings=cfg)

    try:
        chunks = list(
            session.scalars(
                select(Chunk).options(joinedload(Chunk.section)).order_by(Chunk.id.asc())
            ).all()
        )
        corpus_hash = _compute_corpus_hash(chunks)
        warnings: list[str] = []

        try:
            dim = emb.get_dimension()
        except EmbeddingServiceError as exc:
            return VectorIndexSyncReport(
                status="failed",
                collection_name=store.collection_name,
                embedding_model=emb.model_name,
                embedding_dimension=None,
                expected_chunks=len(chunks),
                indexed_chunks=store.count(),
                upserted_chunks=0,
                deleted_stale_chunks=0,
                rebuilt=False,
                corpus_hash=corpus_hash,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                error=str(exc),
            )

        compatible, compat_reason = store.check_compatibility(
            expected_model=emb.model_name,
            expected_dimension=dim,
        )
        rebuilt = False
        if force_rebuild or not compatible:
            if compat_reason:
                warnings.append(f"Rebuilding vector index due to incompatibility: {compat_reason}")
            store.reset_collection()
            rebuilt = True

        existing_hashes = store.get_indexed_hashes()
        sqlite_map = {c.id: c for c in chunks}

        stale_ids = sorted(set(existing_hashes) - set(sqlite_map))
        deleted_count = store.delete_chunk_ids(stale_ids) if stale_ids else 0

        to_upsert: list[Chunk] = []
        for ch in chunks:
            stored_entry = existing_hashes.get(ch.id)
            if (
                stored_entry is None
                or stored_entry[0] != ch.text_hash
                or stored_entry[1] != emb.model_name
            ):
                to_upsert.append(ch)

        if not to_upsert and deleted_count == 0 and not rebuilt:
            manifest = store.read_manifest()
            if manifest is None or manifest.get("corpus_hash") != corpus_hash:
                store.write_manifest(
                    embedding_model=emb.model_name,
                    embedding_dimension=dim,
                    corpus_hash=corpus_hash,
                    indexed_count=len(chunks),
                    chunk_version=CHUNKER_VERSION,
                )
            return VectorIndexSyncReport(
                status="already_in_sync",
                collection_name=store.collection_name,
                embedding_model=emb.model_name,
                embedding_dimension=dim,
                expected_chunks=len(chunks),
                indexed_chunks=store.count(),
                upserted_chunks=0,
                deleted_stale_chunks=0,
                rebuilt=False,
                corpus_hash=corpus_hash,
                elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                warnings=warnings,
            )

        upserted_count = 0
        if to_upsert:
            records = _to_vector_records(to_upsert, embedding_model=emb.model_name)
            batch_size = max(1, cfg.embedding_batch_size)
            for start in range(0, len(records), batch_size):
                batch_records = records[start : start + batch_size]
                vectors = emb.encode_document([r.text for r in batch_records])
                upserted_count += store.upsert_chunks(batch_records, vectors)

        final_count = store.count()
        store.write_manifest(
            embedding_model=emb.model_name,
            embedding_dimension=dim,
            corpus_hash=corpus_hash,
            indexed_count=final_count,
            chunk_version=CHUNKER_VERSION,
        )

        return VectorIndexSyncReport(
            status="completed",
            collection_name=store.collection_name,
            embedding_model=emb.model_name,
            embedding_dimension=dim,
            expected_chunks=len(chunks),
            indexed_chunks=final_count,
            upserted_chunks=upserted_count,
            deleted_stale_chunks=deleted_count,
            rebuilt=rebuilt,
            corpus_hash=corpus_hash,
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            warnings=warnings,
        )
    except Exception as exc:
        return VectorIndexSyncReport(
            status="failed",
            collection_name=store.collection_name,
            embedding_model=emb.model_name,
            embedding_dimension=emb.get_info().dimension,
            expected_chunks=0,
            indexed_chunks=store.count(),
            upserted_chunks=0,
            deleted_stale_chunks=0,
            rebuilt=False,
            corpus_hash="",
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            error=str(exc),
        )
    finally:
        with _REINDEX_LOCK:
            _REINDEX_RUNNING = False


def get_retrieval_system_status(
    session: Session,
    embedding_service: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> RetrievalSystemStatus:
    """Inspect ChromaDB, embedding model, and SQLite FTS5 status without side effects."""
    cfg = settings or get_settings()
    emb = embedding_service or get_embedding_service(cfg)
    store = vector_store or VectorStore(settings=cfg)

    expected_chunks = int(session.scalar(select(func.count(Chunk.id))) or 0)
    emb_info = emb.get_info(load_if_needed=False)
    health = store.health_check(
        expected_model=emb.model_name,
        expected_dimension=emb_info.dimension,
    )
    fts_status = get_fts_status(session)

    reasons: list[str] = []
    if not health.available:
        reasons.append(f"ChromaDB unavailable: {health.error}")
    if not health.compatible and health.error:
        reasons.append(health.error)
    if health.indexed_count != expected_chunks:
        reasons.append(
            f"Vector index out of sync ({health.indexed_count}/{expected_chunks} chunks indexed)"
        )
    if emb_info.error:
        reasons.append(f"Embedding model error: {emb_info.error}")
    if not fts_status.fts5_available:
        reasons.append("SQLite FTS5 unavailable (using Python lexical fallback)")
    elif not fts_status.in_sync:
        reasons.append(f"FTS5 out of sync: {fts_status.reason}")

    index_in_sync = (
        health.available
        and health.compatible
        and health.indexed_count == expected_chunks
        and expected_chunks > 0
    )
    degraded = (not health.available) or (not health.compatible) or (health.indexed_count == 0 and expected_chunks > 0)

    manifest = health.manifest or {}
    last_update = str(manifest["updated_at"]) if manifest.get("updated_at") else None
    manifest_dim = manifest.get("embedding_dimension")
    dim = emb_info.dimension or (int(manifest_dim) if isinstance(manifest_dim, int) else None)

    return RetrievalSystemStatus(
        chroma_available=health.available,
        collection_name=health.collection_name,
        indexed_chunk_count=health.indexed_count,
        expected_chunk_count=expected_chunks,
        index_in_sync=index_in_sync,
        index_compatible=health.compatible,
        embedding_model=emb.model_name,
        embedding_dimension=dim,
        model_loaded=emb_info.loaded,
        last_index_update=last_update,
        fts5_available=fts_status.fts5_available,
        fts5_in_sync=fts_status.in_sync,
        degraded_mode=degraded,
        degraded_reasons=reasons,
    )
