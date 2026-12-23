from __future__ import annotations

from pathlib import Path

import numpy as np
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document, Section
from app.services.retrieval.embedding_service import EmbeddingService
from app.services.retrieval.vector_index_manager import (
    get_retrieval_system_status,
    sync_vector_index,
)
from app.services.retrieval.vector_store import VectorChunkRecord, VectorStore


class _DeterministicModel:
    def __init__(self, dim: int = 8) -> None:
        self.dim = dim

    def get_embedding_dimension(self) -> int:
        return self.dim

    def encode(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        out = []
        for t in texts:
            v = np.zeros((self.dim,), dtype=np.float32)
            tl = t.lower()
            v[0] = 1.0 if "security" in tl or "43a" in tl else 0.1
            v[1] = 1.0 if "consent" in tl or "dpdp" in tl else 0.1
            v[2] = float(len(t) % 7 + 1) * 0.1
            if normalize_embeddings:
                v = v / np.linalg.norm(v)
            out.append(v)
        return np.vstack(out)


def test_chroma_persistence_upsert_filter_delete_and_reopen(tmp_path: Path) -> None:
    chroma_dir = tmp_path / "chroma"
    store = VectorStore(persist_dir=chroma_dir, collection_name="test_col_v1", embedding_model="fake/emb")
    emb = EmbeddingService(model_name="fake/emb", model_loader=lambda _n, _d: _DeterministicModel(8))

    rec1 = VectorChunkRecord(
        chunk_id="IT_ACT_2000_S43A_C01",
        section_id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_number="43A",
        provision_type="section",
        heading="Compensation for failure to protect data",
        chapter_name="CHAPTER IX",
        chunk_index=1,
        page_start=21,
        page_end=22,
        text_hash="h1",
        chunk_version="day2_v2",
        embedding_model="fake/emb",
        text="Reasonable security practices under Section 43A.",
    )
    rec2 = VectorChunkRecord(
        chunk_id="DPDP_ACT_2023_S6_C01",
        section_id="DPDP_ACT_2023_S6",
        document_id="DPDP_ACT_2023",
        provision_number="6",
        provision_type="section",
        heading="Consent",
        chapter_name="CHAPTER II",
        chunk_index=1,
        page_start=5,
        page_end=6,
        text_hash="h2",
        chunk_version="day2_v2",
        embedding_model="fake/emb",
        text="Consent must be free, specific, informed under DPDP Act.",
    )
    vecs = emb.encode_document([rec1.text, rec2.text])
    assert store.upsert_chunks([rec1, rec2], vecs) == 2
    # Duplicate upsert updates without creating duplicates
    assert store.upsert_chunks([rec1], [vecs[0]]) == 1
    assert store.count() == 2

    store.write_manifest("fake/emb", 8, "corpus_h", 2, "day2_v2")

    # Filter query by document_id
    q_vec = emb.encode_query("consent dpdp")
    hits = store.query(q_vec, limit=5, filters={"document_id": "DPDP_ACT_2023"})
    assert len(hits) == 1
    assert hits[0].chunk_id == "DPDP_ACT_2023_S6_C01"

    # Reopen across restart
    reopened = VectorStore(persist_dir=chroma_dir, collection_name="test_col_v1", embedding_model="fake/emb")
    assert reopened.count() == 2
    ok, _ = reopened.check_compatibility("fake/emb", expected_dimension=8)
    assert ok is True

    # Dimension / model mismatch detected
    bad_dim, reason = reopened.check_compatibility("fake/emb", expected_dimension=384)
    assert bad_dim is False and "Dimension mismatch" in (reason or "")
    bad_model, reason2 = reopened.check_compatibility("other/model", expected_dimension=8)
    assert bad_model is False and "Model mismatch" in (reason2 or "")

    reopened.delete_chunk_ids(["DPDP_ACT_2023_S6_C01"])
    assert reopened.count() == 1


def test_vector_index_manager_sync_and_stale_cleanup(db_session: Session, tmp_path: Path) -> None:
    doc = Document(
        id="IT_ACT_2000",
        title="IT Act, 2000",
        short_title="IT Act",
        document_type="act",
        jurisdiction="India",
        year=2000,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/",
    )
    sec = Section(
        id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="43A",
        heading="Compensation",
        full_text="Reasonable security practices.",
        hierarchy_path="CHAPTER IX / SECTION 43A",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="hs1",
    )
    chk = Chunk(
        id="IT_ACT_2000_S43A_C01",
        document_id="IT_ACT_2000",
        section_id="IT_ACT_2000_S43A",
        chunk_index=1,
        text=sec.full_text,
        page_start=21,
        page_end=22,
        text_hash="hc1",
    )
    db_session.add_all([doc, sec, chk])
    db_session.commit()

    emb = EmbeddingService(model_name="fake/emb", model_loader=lambda _n, _d: _DeterministicModel(8))
    store = VectorStore(persist_dir=tmp_path / "chroma_mgr", collection_name="mgr_v1", embedding_model="fake/emb")

    r1 = sync_vector_index(db_session, embedding_service=emb, vector_store=store)
    assert r1.status == "completed"
    assert r1.upserted_chunks == 1
    assert r1.indexed_chunks == 1

    r2 = sync_vector_index(db_session, embedding_service=emb, vector_store=store)
    assert r2.status == "already_in_sync"

    # Delete chunk from SQLite -> stale vector removed
    db_session.delete(chk)
    db_session.commit()
    r3 = sync_vector_index(db_session, embedding_service=emb, vector_store=store)
    assert r3.deleted_stale_chunks == 1
    assert r3.indexed_chunks == 0

    status = get_retrieval_system_status(db_session, embedding_service=emb, vector_store=store)
    assert status.chroma_available is True
    assert status.indexed_chunk_count == 0
