from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any

import chromadb

from app.config import Settings, get_settings

logger = logging.getLogger("niyam.vector_store")

INDEX_MANIFEST_FILENAME = "vector_index_manifest.json"
COLLECTION_SCHEMA_VERSION = "1"


class VectorStoreError(RuntimeError):
    """Raised when ChromaDB persistence, filtering, or compatibility validation fails."""


@dataclass(frozen=True)
class VectorChunkRecord:
    chunk_id: str
    section_id: str
    document_id: str
    provision_number: str
    provision_type: str
    heading: str
    chapter_name: str
    chunk_index: int
    page_start: int
    page_end: int
    text_hash: str
    chunk_version: str
    embedding_model: str
    text: str


@dataclass(frozen=True)
class VectorQueryHit:
    chunk_id: str
    section_id: str
    document_id: str
    provision_number: str
    provision_type: str
    heading: str | None
    text: str
    page_start: int
    page_end: int
    distance: float
    similarity: float
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class VectorStoreHealth:
    available: bool
    collection_name: str
    persist_dir: str
    indexed_count: int
    compatible: bool
    manifest: dict[str, object] | None
    error: str | None = None


def _build_chroma_where(filters: dict[str, str] | None) -> dict[str, object] | None:
    if not filters:
        return None
    clean_items = [(str(k), str(v)) for k, v in filters.items() if v is not None and str(v).strip()]
    if not clean_items:
        return None
    if len(clean_items) == 1:
        k, v = clean_items[0]
        return {k: v}
    return {"$and": [{k: v} for k, v in clean_items]}


class VectorStore:
    """ChromaDB persistent vector store derived from authoritative SQLite legal chunks."""

    def __init__(
        self,
        persist_dir: Path | None = None,
        collection_name: str | None = None,
        embedding_model: str | None = None,
        settings: Settings | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self.persist_dir = Path(persist_dir or cfg.chroma_persist_dir)
        self.collection_name = collection_name or cfg.chroma_collection_name
        self.embedding_model = embedding_model or cfg.embedding_model
        self.manifest_path = self.persist_dir / INDEX_MANIFEST_FILENAME
        self._client: Any | None = None

    def _get_client(self) -> Any:
        if self._client is None:
            self.persist_dir.mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        return self._client

    def get_collection(self) -> Any:
        client = self._get_client()
        return client.get_or_create_collection(
            name=self.collection_name,
            metadata={
                "hnsw:space": "cosine",
                "schema_version": COLLECTION_SCHEMA_VERSION,
                "embedding_model": self.embedding_model,
            },
        )

    def read_manifest(self) -> dict[str, object] | None:
        if not self.manifest_path.exists():
            return None
        try:
            data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def write_manifest(
        self,
        embedding_model: str,
        embedding_dimension: int,
        corpus_hash: str,
        indexed_count: int,
        chunk_version: str,
    ) -> dict[str, object]:
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        payload: dict[str, object] = {
            "collection_name": self.collection_name,
            "schema_version": COLLECTION_SCHEMA_VERSION,
            "embedding_model": embedding_model,
            "embedding_dimension": embedding_dimension,
            "corpus_hash": corpus_hash,
            "chunk_version": chunk_version,
            "indexed_count": indexed_count,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        tmp = self.manifest_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(self.manifest_path)
        return payload

    def check_compatibility(
        self,
        expected_model: str,
        expected_dimension: int | None = None,
    ) -> tuple[bool, str | None]:
        manifest = self.read_manifest()
        if manifest is None:
            if self.count() == 0:
                return True, None
            return False, "Vector collection contains vectors without an index manifest"

        m_model = manifest.get("embedding_model")
        if m_model != expected_model:
            return False, f"Model mismatch: index uses '{m_model}', configured model is '{expected_model}'"

        m_dim = manifest.get("embedding_dimension")
        if expected_dimension is not None and m_dim != expected_dimension:
            return False, f"Dimension mismatch: index has {m_dim}, model produces {expected_dimension}"

        return True, None

    def upsert_chunks(
        self,
        chunks: list[VectorChunkRecord],
        embeddings: list[list[float]],
    ) -> int:
        if len(chunks) != len(embeddings):
            raise VectorStoreError(
                f"Chunk/embedding length mismatch: {len(chunks)} chunks vs {len(embeddings)} embeddings"
            )
        if not chunks:
            return 0

        collection = self.get_collection()
        ids = [c.chunk_id for c in chunks]
        documents = [c.text for c in chunks]
        metadatas = [
            {
                "document_id": str(c.document_id),
                "section_id": str(c.section_id),
                "provision_number": str(c.provision_number),
                "provision_type": str(c.provision_type),
                "heading": str(c.heading or ""),
                "chapter_name": str(c.chapter_name or ""),
                "chunk_index": int(c.chunk_index),
                "page_start": int(c.page_start),
                "page_end": int(c.page_end),
                "text_hash": str(c.text_hash),
                "chunk_version": str(c.chunk_version),
                "embedding_model": str(c.embedding_model),
            }
            for c in chunks
        ]
        try:
            collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=documents,
                metadatas=metadatas,
            )
            return len(chunks)
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB upsert failed: {exc}") from exc

    def query(
        self,
        embedding: list[float],
        limit: int = 20,
        filters: dict[str, str] | None = None,
    ) -> list[VectorQueryHit]:
        if limit <= 0:
            return []
        collection = self.get_collection()
        total = collection.count()
        if total == 0:
            return []

        where = _build_chroma_where(filters)
        n_results = min(limit, total)
        try:
            raw = collection.query(
                query_embeddings=[embedding],
                n_results=n_results,
                where=where,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB query failed: {exc}") from exc

        ids_list = (raw.get("ids") or [[]])[0]
        docs_list = (raw.get("documents") or [[]])[0]
        metas_list = (raw.get("metadatas") or [[]])[0]
        dists_list = (raw.get("distances") or [[]])[0]

        hits: list[VectorQueryHit] = []
        for idx, cid in enumerate(ids_list):
            meta = metas_list[idx] if idx < len(metas_list) and metas_list[idx] else {}
            doc_text = docs_list[idx] if idx < len(docs_list) and docs_list[idx] else ""
            dist = float(dists_list[idx]) if idx < len(dists_list) else 1.0
            # With cosine space configured, distance is in [0, 2]; similarity = 1 - distance clamped to [0, 1].
            similarity = max(0.0, min(1.0, round(1.0 - dist, 4)))
            heading_val = str(meta.get("heading") or "").strip() or None
            hits.append(
                VectorQueryHit(
                    chunk_id=str(cid),
                    section_id=str(meta.get("section_id", "")),
                    document_id=str(meta.get("document_id", "")),
                    provision_number=str(meta.get("provision_number", "")),
                    provision_type=str(meta.get("provision_type", "")),
                    heading=heading_val,
                    text=str(doc_text),
                    page_start=int(meta.get("page_start", 0)),
                    page_end=int(meta.get("page_end", 0)),
                    distance=round(dist, 4),
                    similarity=similarity,
                    metadata=dict(meta),
                )
            )
        return hits

    def delete_chunk_ids(self, chunk_ids: list[str]) -> int:
        if not chunk_ids:
            return 0
        collection = self.get_collection()
        try:
            collection.delete(ids=chunk_ids)
            return len(chunk_ids)
        except Exception as exc:
            raise VectorStoreError(f"ChromaDB delete failed: {exc}") from exc

    def get_indexed_ids(self) -> set[str]:
        collection = self.get_collection()
        if collection.count() == 0:
            return set()
        raw = collection.get(include=[])
        return {str(cid) for cid in (raw.get("ids") or [])}

    def get_indexed_hashes(self) -> dict[str, tuple[str, str]]:
        """Return mapping of chunk_id -> (text_hash, embedding_model) stored in Chroma."""
        collection = self.get_collection()
        if collection.count() == 0:
            return {}
        raw = collection.get(include=["metadatas"])
        ids = raw.get("ids") or []
        metas = raw.get("metadatas") or []
        out: dict[str, tuple[str, str]] = {}
        for idx, cid in enumerate(ids):
            meta = metas[idx] if idx < len(metas) and metas[idx] else {}
            out[str(cid)] = (
                str(meta.get("text_hash", "")),
                str(meta.get("embedding_model", "")),
            )
        return out

    def count(self) -> int:
        try:
            return int(self.get_collection().count())
        except Exception:
            return 0

    def reset_collection(self) -> None:
        client = self._get_client()
        try:
            client.delete_collection(name=self.collection_name)
        except Exception:
            pass
        if self.manifest_path.exists():
            self.manifest_path.unlink(missing_ok=True)
        self.get_collection()

    def health_check(
        self,
        expected_model: str | None = None,
        expected_dimension: int | None = None,
    ) -> VectorStoreHealth:
        try:
            count = self.count()
            manifest = self.read_manifest()
            compatible = True
            compat_err: str | None = None
            if expected_model:
                compatible, compat_err = self.check_compatibility(
                    expected_model=expected_model,
                    expected_dimension=expected_dimension,
                )
            return VectorStoreHealth(
                available=True,
                collection_name=self.collection_name,
                persist_dir=str(self.persist_dir),
                indexed_count=count,
                compatible=compatible,
                manifest=manifest,
                error=compat_err,
            )
        except Exception as exc:
            return VectorStoreHealth(
                available=False,
                collection_name=self.collection_name,
                persist_dir=str(self.persist_dir),
                indexed_count=0,
                compatible=False,
                manifest=None,
                error=str(exc),
            )
