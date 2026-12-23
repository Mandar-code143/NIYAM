from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from sqlalchemy.orm import Session

from app.database.models import Chunk, Document, Section
from app.services.retrieval.embedding_service import EmbeddingService, EmbeddingServiceError
from app.services.retrieval.fts_index_manager import sync_fts_indexes
from app.services.retrieval.fusion import RetrievalCandidate, fuse_rrf
from app.services.retrieval.hybrid_retriever import hybrid_retrieve
from app.services.retrieval.vector_index_manager import sync_vector_index
from app.services.retrieval.vector_store import VectorStore


def _rc(cid: str, sid: str, method: str, rank: int, sim: float | None = None) -> RetrievalCandidate:
    return RetrievalCandidate(
        candidate_id=cid,
        chunk_id=cid,
        section_id=sid,
        document_id="IT_ACT_2000",
        document_title="Information Technology Act, 2000",
        provision_type="section",
        provision_number="43A",
        heading="Heading",
        text="Statutory text",
        page_start=21,
        page_end=22,
        retrieval_method=method,
        channel_rank=rank,
        raw_score=0.8,
        similarity=sim,
        official_url="https://indiacode.gov.in/",
    )


def test_rrf_formula_dedupe_weights_and_diversity() -> None:
    ch_exact = [_rc("S43A_C01", "S43A", "exact_identifier", 1)]
    ch_lex = [
        _rc("S43A_C01", "S43A", "fts5", 1),
        _rc("S43A_C01", "S43A", "fts5", 2),  # duplicate inside channel ignored
        _rc("S66_C01", "S66", "fts5", 3),
    ]
    ch_sem = [
        _rc("S66_C01", "S66", "semantic", 1, sim=0.85),
        _rc("S43A_C01", "S43A", "semantic", 2, sim=0.80),
        _rc("S43A_C02", "S43A", "semantic", 3, sim=0.75),
        _rc("S43A_C03", "S43A", "semantic", 4, sim=0.70),
    ]
    diverse, all_fused = fuse_rrf(
        {"exact_identifier": ch_exact, "lexical": ch_lex, "semantic": ch_sem},
        rrf_k=60,
        channel_weights={"exact_identifier": 3.0, "lexical": 1.0, "semantic": 1.0},
        max_results=5,
        max_chunks_per_section=2,
    )
    expected_s43a_c01 = 3.0 / 61.0 + 1.0 / 61.0 + 1.0 / 62.0
    assert all_fused[0].candidate_id == "S43A_C01"
    assert pytest.approx(all_fused[0].rrf_score, abs=1e-5) == expected_s43a_c01
    assert all_fused[0].exact_rank == 1
    assert all_fused[0].lexical_rank == 1
    assert all_fused[0].semantic_rank == 2
    # Diversity policy caps S43A at 2 chunks in diverse output
    s43a_diverse = [c for c in diverse if c.section_id == "S43A"]
    assert len(s43a_diverse) == 2

    empty_div, empty_all = fuse_rrf({})
    assert empty_div == [] and empty_all == []


class _ConceptModel:
    def get_embedding_dimension(self) -> int:
        return 4

    def encode(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        vecs = []
        for t in texts:
            tl = t.lower()
            v = np.array(
                [
                    1.0 if ("breach" in tl or "leaked" in tl) else 0.1,
                    1.0 if ("sensitive" in tl or "43a" in tl) else 0.1,
                    1.0 if ("gazette" in tl or "electronic" in tl) else 0.1,
                    0.2,
                ],
                dtype=np.float32,
            )
            if normalize_embeddings:
                v = v / np.linalg.norm(v)
            vecs.append(v)
        return np.vstack(vecs)


def test_hybrid_retriever_exact_paraphrase_ambiguous_and_degraded_mode(
    db_session: Session,
    tmp_path: Path,
) -> None:
    d1 = Document(
        id="IT_ACT_2000",
        title="Information Technology Act, 2000",
        short_title="IT Act, 2000",
        document_type="act",
        jurisdiction="India",
        year=2000,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/",
    )
    d2 = Document(
        id="DPDP_ACT_2023",
        title="Digital Personal Data Protection Act, 2023",
        short_title="DPDP Act, 2023",
        document_type="act",
        jurisdiction="India",
        year=2023,
        issuing_authority="MeitY",
        official_url="https://www.meity.gov.in/",
    )
    s8_it = Section(
        id="IT_ACT_2000_S8",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="8",
        heading="Publication in Electronic Gazette",
        full_text="8. Publication of rules in Electronic Gazette.",
        hierarchy_path="CHAPTER III / SECTION 8",
        page_start=12,
        page_end=12,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="h_it8",
    )
    s8_dp = Section(
        id="DPDP_ACT_2023_S8",
        document_id="DPDP_ACT_2023",
        provision_type="section",
        provision_number="8",
        heading="General obligations of Data Fiduciary",
        full_text="8. Data Fiduciary shall notify personal data breach to Board.",
        hierarchy_path="CHAPTER II / SECTION 8",
        page_start=7,
        page_end=8,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="h_dp8",
    )
    c1 = Chunk(
        id="IT_ACT_2000_S8_C01",
        document_id="IT_ACT_2000",
        section_id="IT_ACT_2000_S8",
        chunk_index=1,
        text=s8_it.full_text,
        page_start=12,
        page_end=12,
        text_hash="h_it8",
    )
    c2 = Chunk(
        id="DPDP_ACT_2023_S8_C01",
        document_id="DPDP_ACT_2023",
        section_id="DPDP_ACT_2023_S8",
        chunk_index=1,
        text=s8_dp.full_text,
        page_start=7,
        page_end=8,
        text_hash="h_dp8",
    )
    db_session.add_all([d1, d2, s8_it, s8_dp, c1, c2])
    db_session.commit()
    sync_fts_indexes(db_session)

    emb = EmbeddingService(model_name="fake/concept", model_loader=lambda _n, _d: _ConceptModel())
    store = VectorStore(persist_dir=tmp_path / "chroma", collection_name="hyb_v1", embedding_model="fake/concept")
    sync_vector_index(db_session, embedding_service=emb, vector_store=store)

    # 1. Ambiguous bare Section 8 query surfaces both IT Act S8 and DPDP Act S8
    amb = hybrid_retrieve(db_session, "Explain Section 8", embedding_service=emb, vector_store=store)
    assert amb.ambiguous_identifier is True
    assert {c.section_id for c in amb.final_evidence} == {"IT_ACT_2000_S8", "DPDP_ACT_2023_S8"}
    assert "semantic" in amb.methods_used and "rrf" in amb.methods_used

    # 2. Paraphrase query ("leaked" maps semantically to "breach" in DPDP S8)
    para = hybrid_retrieve(db_session, "What happens if user data is leaked?", embedding_service=emb, vector_store=store)
    assert para.final_evidence[0].section_id == "DPDP_ACT_2023_S8"

    # 3. Degraded mode when embedding model fails (falls back to FTS5/lexical cleanly)
    broken_emb = EmbeddingService(
        model_name="broken/model",
        model_loader=lambda _n, _d: (_ for _ in ()).throw(EmbeddingServiceError("no network")),
    )
    deg = hybrid_retrieve(
        db_session,
        "Electronic Gazette publication",
        embedding_service=broken_emb,
        vector_store=store,
    )
    assert deg.degraded_mode is True
    assert "semantic" not in deg.methods_used
    assert deg.final_evidence[0].section_id == "IT_ACT_2000_S8"
