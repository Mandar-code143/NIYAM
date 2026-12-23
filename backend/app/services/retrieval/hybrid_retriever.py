from __future__ import annotations

from dataclasses import dataclass, field, replace
import time
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import Settings, get_settings
from app.database.models import Chunk, Section
from app.services.retrieval.basic_retriever import (
    extract_legal_identifiers,
    infer_document_hints,
    search_chunks_lexical,
)
from app.services.retrieval.embedding_service import (
    EmbeddingService,
    EmbeddingServiceError,
    get_embedding_service,
)
from app.services.retrieval.fusion import FusedCandidate, RetrievalCandidate, fuse_rrf
from app.services.retrieval.vector_store import VectorStore, VectorStoreError


@dataclass(frozen=True)
class HybridRetrievalResult:
    query_id: str
    query: str
    recognized_identifiers: list[str]
    ambiguous_identifier: bool
    document_filter: str | None
    methods_used: list[str]
    fusion_method: str
    rrf_k: int
    candidate_count: int
    final_evidence: list[FusedCandidate]
    all_fused_candidates: list[FusedCandidate]
    exact_result_count: int
    lexical_result_count: int
    semantic_result_count: int
    embedding_model: str
    vector_index_status: str  # "available" | "unavailable" | "incompatible" | "disabled"
    degraded_mode: bool
    degraded_reasons: list[str] = field(default_factory=list)
    timings_ms: dict[str, float] = field(default_factory=dict)

    def to_diagnostics_dict(self) -> dict[str, object]:
        return {
            "query_id": self.query_id,
            "recognized_identifiers": self.recognized_identifiers,
            "ambiguous_identifier": self.ambiguous_identifier,
            "document_filter": self.document_filter,
            "methods_used": self.methods_used,
            "fusion_method": self.fusion_method,
            "rrf_k": self.rrf_k,
            "exact_result_count": self.exact_result_count,
            "lexical_result_count": self.lexical_result_count,
            "semantic_result_count": self.semantic_result_count,
            "candidate_count": self.candidate_count,
            "fused_result_count": len(self.all_fused_candidates),
            "evidence_count": len(self.final_evidence),
            "final_evidence_count": len(self.final_evidence),
            "embedding_model": self.embedding_model,
            "index_status": self.vector_index_status,
            "vector_index_status": self.vector_index_status,
            "degraded_mode": self.degraded_mode,
            "degraded_reasons": self.degraded_reasons,
            "timings_ms": self.timings_ms,
        }


def _exact_identifier_candidates(
    session: Session,
    query: str,
    identifiers: list[str],
    doc_hints: list[str],
    document_id: str | None,
    allowed_document_ids: set[str] | None = None,
) -> tuple[list[RetrievalCandidate], bool]:
    if not identifiers:
        return [], False

    stmt = (
        select(Section)
        .options(joinedload(Section.document), joinedload(Section.chunks))
    )
    if document_id:
        stmt = stmt.where(Section.document_id == document_id)
    elif allowed_document_ids is not None:
        if not allowed_document_ids:
            return [], False
        stmt = stmt.where(Section.document_id.in_(allowed_document_ids))
    sections = list(session.scalars(stmt).unique().all())
    if not sections:
        return [], False

    q_lower = query.lower()
    matched_sections: list[tuple[Section, float]] = []
    for sec in sections:
        for ident in identifiers:
            if sec.id.upper() == ident or sec.provision_number.upper() == ident:
                score = 0.90
                if sec.id.upper() == ident:
                    score = 1.0
                elif doc_hints and sec.document_id in doc_hints:
                    score = 0.98
                if sec.provision_type == "rule" and "rule" in q_lower:
                    score = min(0.99, score + 0.04)
                elif sec.provision_type == "section" and "section" in q_lower:
                    score = min(0.99, score + 0.04)
                matched_sections.append((sec, score))
                break

    # Ambiguity check: same bare number matched across multiple documents without document hint/filter
    distinct_docs = {sec.document_id for sec, _ in matched_sections}
    ambiguous = (
        len(distinct_docs) > 1
        and document_id is None
        and len(doc_hints) == 0
        and not any("_" in ident for ident in identifiers)
    )

    matched_sections.sort(key=lambda item: (-item[1], item[0].document_id, item[0].page_start))

    candidates: list[RetrievalCandidate] = []
    rank = 1
    for sec, score in matched_sections:
        doc = sec.document
        ordered_chunks = sorted(sec.chunks, key=lambda c: c.chunk_index)
        if ordered_chunks:
            for ch in ordered_chunks:
                candidates.append(
                    RetrievalCandidate(
                        candidate_id=ch.id,
                        chunk_id=ch.id,
                        section_id=sec.id,
                        document_id=sec.document_id,
                        document_title=doc.title,
                        provision_type=sec.provision_type,
                        provision_number=sec.provision_number,
                        heading=sec.heading,
                        text=ch.text,
                        page_start=ch.page_start,
                        page_end=ch.page_end,
                        retrieval_method="exact_identifier",
                        channel_rank=rank,
                        raw_score=score,
                        similarity=None,
                        official_url=doc.official_url,
                        granularity="chunk",
                    )
                )
                rank += 1
        else:
            candidates.append(
                RetrievalCandidate(
                    candidate_id=sec.id,
                    chunk_id=None,
                    section_id=sec.id,
                    document_id=sec.document_id,
                    document_title=doc.title,
                    provision_type=sec.provision_type,
                    provision_number=sec.provision_number,
                    heading=sec.heading,
                    text=sec.full_text,
                    page_start=sec.page_start,
                    page_end=sec.page_end,
                    retrieval_method="exact_identifier",
                    channel_rank=rank,
                    raw_score=score,
                    similarity=None,
                    official_url=doc.official_url,
                    granularity="provision",
                )
            )
            rank += 1

    return candidates, ambiguous


def hybrid_retrieve(
    session: Session,
    query: str,
    document_id: str | None = None,
    allowed_document_ids: set[str] | None = None,
    limit: int | None = None,
    enable_semantic: bool = True,
    force_lexical_fallback: bool = False,
    max_chunks_per_section: int = 2,
    embedding_service: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> HybridRetrievalResult:
    """
    Execute Day 2 Hybrid Retrieval (Exact Identifier + Chunk FTS5/Lexical + Semantic ChromaDB)
    combined with weighted Reciprocal Rank Fusion (RRF).
    """
    cfg = settings or get_settings()
    top_k = limit or cfg.max_retrieval_results
    per_channel = cfg.retrieval_candidates_per_channel
    cleaned_query = query.strip()
    query_id = str(uuid.uuid4())
    t_total_start = time.perf_counter()

    if not cleaned_query:
        return HybridRetrievalResult(
            query_id=query_id,
            query=cleaned_query,
            recognized_identifiers=[],
            ambiguous_identifier=False,
            document_filter=document_id,
            methods_used=[],
            fusion_method="reciprocal_rank_fusion",
            rrf_k=cfg.rrf_k,
            candidate_count=0,
            final_evidence=[],
            all_fused_candidates=[],
            exact_result_count=0,
            lexical_result_count=0,
            semantic_result_count=0,
            embedding_model=cfg.embedding_model,
            vector_index_status="disabled" if not enable_semantic else "unavailable",
            degraded_mode=False,
            degraded_reasons=[],
            timings_ms={"total_retrieval": 0.0},
        )

    identifiers = extract_legal_identifiers(cleaned_query)
    doc_hints = [document_id] if document_id else infer_document_hints(cleaned_query)

    methods_used: list[str] = []
    degraded_reasons: list[str] = []
    timings: dict[str, float] = {}

    # 1. Exact Identifier Channel
    t0 = time.perf_counter()
    exact_cands, ambiguous = _exact_identifier_candidates(
        session=session,
        query=cleaned_query,
        identifiers=identifiers,
        doc_hints=doc_hints,
        document_id=document_id,
        allowed_document_ids=allowed_document_ids,
    )
    timings["exact_search"] = round((time.perf_counter() - t0) * 1000.0, 2)
    if exact_cands:
        methods_used.append("exact_identifier")

    # 2. Chunk-level Lexical Channel (FTS5 with Python lexical fallback)
    t1 = time.perf_counter()
    lex_hits, lex_method = search_chunks_lexical(
        session=session,
        query=cleaned_query,
        document_id=document_id,
        limit=(per_channel * 3 if allowed_document_ids is not None and not document_id else per_channel),
        force_fallback=force_lexical_fallback,
    )
    if allowed_document_ids is not None:
        lex_hits = [(chunk, score, m) for chunk, score, m in lex_hits if chunk.document_id in allowed_document_ids][:per_channel]
    timings["lexical_search"] = round((time.perf_counter() - t1) * 1000.0, 2)

    lexical_cands: list[RetrievalCandidate] = []
    for rank_idx, (chunk, score, method_label) in enumerate(lex_hits, start=1):
        sec = chunk.section
        doc = sec.document if sec else None
        if sec is None or doc is None:
            continue
        boosted = score + (0.05 if doc_hints and chunk.document_id in doc_hints else 0.0)
        lexical_cands.append(
            RetrievalCandidate(
                candidate_id=chunk.id,
                chunk_id=chunk.id,
                section_id=chunk.section_id,
                document_id=chunk.document_id,
                document_title=doc.title,
                provision_type=sec.provision_type,
                provision_number=sec.provision_number,
                heading=sec.heading,
                text=chunk.text,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                retrieval_method=method_label,
                channel_rank=rank_idx,
                raw_score=round(min(0.92, boosted), 4),
                similarity=None,
                official_url=doc.official_url,
                granularity="chunk",
            )
        )
    if lexical_cands:
        methods_used.append(lex_method)

    # 3. Semantic Vector Channel (ChromaDB + Sentence-Transformers)
    semantic_cands: list[RetrievalCandidate] = []
    vector_status = "disabled"
    degraded_mode = False
    emb_svc = embedding_service or (get_embedding_service(cfg) if enable_semantic else None)
    v_store = vector_store or (VectorStore(settings=cfg) if enable_semantic else None)
    model_name_used = emb_svc.model_name if emb_svc else cfg.embedding_model

    if enable_semantic and emb_svc is not None and v_store is not None:
        health = v_store.health_check(expected_model=emb_svc.model_name)
        if not health.available:
            vector_status = "unavailable"
            degraded_mode = True
            degraded_reasons.append(f"Vector store unavailable: {health.error}")
        elif not health.compatible:
            vector_status = "incompatible"
            degraded_mode = True
            degraded_reasons.append(health.error or "Vector index incompatible with configured model")
        elif health.indexed_count == 0:
            vector_status = "unavailable"
            degraded_mode = True
            degraded_reasons.append("Vector collection is empty; run vector re-indexing")
        else:
            try:
                t_emb = time.perf_counter()
                q_vec = emb_svc.encode_query(cleaned_query)
                timings["query_embedding"] = round((time.perf_counter() - t_emb) * 1000.0, 2)

                # Re-verify dimension compatibility now that model is loaded
                dim = emb_svc.get_dimension()
                compat_ok, compat_err = v_store.check_compatibility(
                    expected_model=emb_svc.model_name,
                    expected_dimension=dim,
                )
                if not compat_ok:
                    vector_status = "incompatible"
                    degraded_mode = True
                    degraded_reasons.append(compat_err or "Embedding dimension mismatch")
                else:
                    t_sem = time.perf_counter()
                    filters = {"document_id": document_id} if document_id else None
                    sem_limit = per_channel * 3 if allowed_document_ids is not None and not document_id else per_channel
                    hits = v_store.query(embedding=q_vec, limit=sem_limit, filters=filters)
                    if allowed_document_ids is not None:
                        hits = [h for h in hits if h.document_id in allowed_document_ids][:per_channel]
                    timings["semantic_search"] = round((time.perf_counter() - t_sem) * 1000.0, 2)
                    vector_status = "available"

                    # Enrich official_url & verify chunk still exists in SQLite
                    hit_sec_ids = {h.section_id for h in hits if h.section_id}
                    db_sections = {
                        s.id: s
                        for s in session.scalars(
                            select(Section)
                            .options(joinedload(Section.document))
                            .where(Section.id.in_(hit_sec_ids))
                        ).all()
                    } if hit_sec_ids else {}

                    rank_counter = 1
                    for hit in hits:
                        sec = db_sections.get(hit.section_id)
                        if sec is None or sec.document is None:
                            continue
                        semantic_cands.append(
                            RetrievalCandidate(
                                candidate_id=hit.chunk_id,
                                chunk_id=hit.chunk_id,
                                section_id=hit.section_id,
                                document_id=hit.document_id,
                                document_title=sec.document.title,
                                provision_type=sec.provision_type,
                                provision_number=sec.provision_number,
                                heading=sec.heading,
                                text=hit.text,
                                page_start=hit.page_start or sec.page_start,
                                page_end=hit.page_end or sec.page_end,
                                retrieval_method="semantic",
                                channel_rank=rank_counter,
                                raw_score=hit.distance,
                                similarity=hit.similarity,
                                official_url=sec.document.official_url,
                                granularity="chunk",
                            )
                        )
                        rank_counter += 1
                    if semantic_cands:
                        methods_used.append("semantic")
            except (EmbeddingServiceError, VectorStoreError, ValueError) as exc:
                vector_status = "unavailable"
                degraded_mode = True
                degraded_reasons.append(f"Semantic search degraded to lexical fallback: {exc}")

    # 4. Reciprocal Rank Fusion
    t_fus = time.perf_counter()
    channel_map: dict[str, list[RetrievalCandidate]] = {}
    if exact_cands:
        channel_map["exact_identifier"] = exact_cands
    if lexical_cands:
        channel_map["lexical"] = lexical_cands
    if semantic_cands:
        channel_map["semantic"] = semantic_cands

    # Align cross-instrument ranking when the query explicitly names statutory instruments
    # without locking out unhinted strong dual-channel matches.
    if document_id is None and doc_hints and cfg.rrf_doc_hint_weight > 0:
        hint_set = set(doc_hints)
        hint_cands: list[RetrievalCandidate] = []
        seen_hint_ids: set[str] = set()
        for src_cand in [*lexical_cands, *semantic_cands]:
            if src_cand.document_id in hint_set and src_cand.candidate_id not in seen_hint_ids:
                seen_hint_ids.add(src_cand.candidate_id)
                hint_cands.append(
                    replace(
                        src_cand,
                        retrieval_method="document_hint",
                        channel_rank=len(hint_cands) + 1,
                    )
                )
        if hint_cands:
            channel_map["document_hint"] = hint_cands

    final_evidence, all_fused = fuse_rrf(
        channel_results=channel_map,
        rrf_k=cfg.rrf_k,
        channel_weights={
            "exact_identifier": cfg.rrf_exact_weight,
            "lexical": cfg.rrf_lexical_weight,
            "semantic": cfg.rrf_semantic_weight,
            "document_hint": cfg.rrf_doc_hint_weight,
        },
        max_results=top_k,
        max_chunks_per_section=max_chunks_per_section,
    )
    timings["fusion"] = round((time.perf_counter() - t_fus) * 1000.0, 2)
    if final_evidence:
        methods_used.append("rrf")

    timings["total_retrieval"] = round((time.perf_counter() - t_total_start) * 1000.0, 2)
    distinct_candidates = {
        c.candidate_id
        for cands in channel_map.values()
        for c in cands
    }

    return HybridRetrievalResult(
        query_id=query_id,
        query=cleaned_query,
        recognized_identifiers=identifiers,
        ambiguous_identifier=ambiguous,
        document_filter=document_id,
        methods_used=methods_used,
        fusion_method="reciprocal_rank_fusion",
        rrf_k=cfg.rrf_k,
        candidate_count=len(distinct_candidates),
        final_evidence=final_evidence,
        all_fused_candidates=all_fused,
        exact_result_count=len(exact_cands),
        lexical_result_count=len(lexical_cands),
        semantic_result_count=len(semantic_cands),
        embedding_model=model_name_used,
        vector_index_status=vector_status,
        degraded_mode=degraded_mode,
        degraded_reasons=degraded_reasons,
        timings_ms=timings,
    )
