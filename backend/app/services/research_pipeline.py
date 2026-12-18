from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import Answer, AnswerClaim, AnswerClaimCitation, Citation, Thread, utc_now
from app.database.schemas import (
    CitationResponse,
    ClaimResponse,
    ClosestSectionResponse,
    EvidenceResponse,
    ResearchResponse,
)
from app.services.citation_verifier import (
    CitationCandidate,
    verify_citations,
    verify_claims_support,
)
from app.services.generation.gemini_service import (
    GeminiGenerationError,
    GeminiNotConfiguredError,
    GeminiService,
    LLMGenerator,
)
from app.services.refusal_service import (
    REFUSAL_CITATION_VALIDATION_FAILED,
    REFUSAL_GENERATION_UNAVAILABLE,
    REFUSAL_OUT_OF_SCOPE,
    assess_evidence_sufficiency,
    screen_query_scope,
)
from app.services.retrieval.basic_retriever import RetrievedPassage
from app.services.retrieval.closest_sections import (
    ClosestSectionSuggestion,
    select_closest_sections,
)
from app.services.retrieval.embedding_service import EmbeddingService
from app.services.retrieval.fusion import FusedCandidate
from app.services.retrieval.hybrid_retriever import hybrid_retrieve
from app.services.retrieval.vector_store import VectorStore


def _ensure_thread(
    session: Session,
    thread_id: str | None,
    question: str,
    activity_at: datetime | None = None,
) -> str | None:
    if not thread_id:
        return None
    ts = activity_at or utc_now()
    existing = session.get(Thread, thread_id)
    if existing is not None:
        existing.updated_at = ts
        session.flush()
        return existing.id
    thread = Thread(
        id=thread_id,
        title=question.strip()[:120] or "Research session",
        metadata_json=json.dumps({"created_via": "research_pipeline"}),
        created_at=ts,
        updated_at=ts,
    )
    session.add(thread)
    session.flush()
    return thread.id


def _fused_to_evidence_schema(candidates: list[FusedCandidate]) -> list[EvidenceResponse]:
    return [
        EvidenceResponse(
            section_id=c.section_id,
            document_id=c.document_id,
            provision_number=c.provision_number,
            heading=c.heading,
            text=c.text,
            page_start=c.page_start,
            page_end=c.page_end,
            score=c.rrf_score,
            retrieval_method="+".join(c.contributing_channels) or "rrf",
            chunk_id=c.chunk_id,
            contributing_channels=list(c.contributing_channels),
            fused_rank=c.fused_rank,
            channel_ranks=dict(c.channel_ranks),
            granularity=c.granularity,
        )
        for c in candidates
    ]


def _fused_to_llm_passages(candidates: list[FusedCandidate]) -> list[RetrievedPassage]:
    return [
        RetrievedPassage(
            section_id=c.section_id,
            document_id=c.document_id,
            document_title=c.document_title,
            provision_type=c.provision_type,
            provision_number=c.provision_number,
            heading=c.heading,
            text=c.text,
            page_start=c.page_start,
            page_end=c.page_end,
            score=c.rrf_score,
            retrieval_method="+".join(c.contributing_channels) or "rrf",
            official_url=c.official_url,
        )
        for c in candidates
    ]


def _closest_to_schema(items: list[ClosestSectionSuggestion]) -> list[ClosestSectionResponse]:
    return [
        ClosestSectionResponse(
            section_id=item.section_id,
            document_id=item.document_id,
            document_title=item.document_title,
            provision_type=item.provision_type,
            provision_number=item.provision_number,
            heading=item.heading,
            page_start=item.page_start,
            page_end=item.page_end,
            match_channels=list(item.match_channels),
            suggestion_only=True,
            official_url=item.official_url,
            reason=item.reason,
        )
        for item in items
    ]


def run_research_query(
    session: Session,
    question: str,
    thread_id: str | None = None,
    document_id: str | None = None,
    enable_semantic: bool = True,
    llm_service: LLMGenerator | None = None,
    embedding_service: EmbeddingService | None = None,
    vector_store: VectorStore | None = None,
    settings: Settings | None = None,
) -> ResearchResponse:
    """Execute the complete Day 2 hybrid legal research pipeline end-to-end."""
    cfg = settings or get_settings()
    cleaned_question = question.strip()
    if not cleaned_question:
        raise ValueError("Question must not be empty")
    if len(cleaned_question) > cfg.max_question_chars:
        raise ValueError(f"Question exceeds maximum length of {cfg.max_question_chars} characters")

    # 1. Conservative zero-LLM domain scope check
    in_scope, scope_msg = screen_query_scope(cleaned_question)
    if not in_scope:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question, activity_at=now)
        refusal_msg = scope_msg or (
            "This question appears outside the scope of Indian IT and data protection statutory law."
        )
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text=refusal_msg,
            answerable=False,
            model_name=None,
            retrieval_metadata_json=json.dumps({"screened_out": True, "refusal_reason": REFUSAL_OUT_OF_SCOPE}),
            status=REFUSAL_OUT_OF_SCOPE,
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            thread_id=resolved_thread,
            answerable=False,
            answer=refusal_msg,
            claims=[],
            citations=[],
            evidence=[],
            refusal_reason=REFUSAL_OUT_OF_SCOPE,
            refusal_message=refusal_msg,
            closest_sections=[],
            retrieval={
                "recognized_identifiers": [],
                "methods_used": [],
                "evidence_count": 0,
                "degraded_mode": False,
            },
            processing={
                "status": REFUSAL_OUT_OF_SCOPE,
                "citation_validation": "skipped",
                "gemini_configured": bool(cfg.gemini_api_key),
            },
            created_at=now,
        )

    # 2. Hybrid Retrieval (Exact Identifier + Chunk FTS5/Lexical + Semantic ChromaDB + RRF)
    retrieval = hybrid_retrieve(
        session=session,
        query=cleaned_question,
        document_id=document_id,
        limit=cfg.max_retrieval_results,
        enable_semantic=enable_semantic,
        embedding_service=embedding_service,
        vector_store=vector_store,
        settings=cfg,
    )
    evidence_models = _fused_to_evidence_schema(retrieval.final_evidence)
    retrieval_meta = retrieval.to_diagnostics_dict()

    # 3. Evidence sufficiency assessment (refusal + closest suggestions before LLM call)
    assessment = assess_evidence_sufficiency(cleaned_question, retrieval, settings=cfg)
    if not assessment.sufficient:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question, activity_at=now)
        closest_models = _closest_to_schema(assessment.closest_sections)
        refusal_reason = assessment.refusal_reason or "insufficient_evidence"
        refusal_msg = assessment.refusal_message or (
            "NIYAM could not identify sufficient statutory evidence to answer this question reliably."
        )
        meta_to_store = retrieval_meta | {
            "sufficiency": assessment.indicators,
            "closest_section_ids": [c.section_id for c in closest_models],
            "closest_sections": [c.model_dump() for c in closest_models],
        }
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text=refusal_msg,
            answerable=False,
            model_name=None,
            retrieval_metadata_json=json.dumps(meta_to_store),
            status=refusal_reason,
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            thread_id=resolved_thread,
            answerable=False,
            answer=refusal_msg,
            claims=[],
            citations=[],
            evidence=evidence_models,
            refusal_reason=refusal_reason,
            refusal_message=refusal_msg,
            closest_sections=closest_models,
            retrieval=retrieval_meta,
            processing={
                "status": refusal_reason,
                "citation_validation": "skipped",
                "gemini_configured": bool(cfg.gemini_api_key),
            },
            created_at=now,
        )

    # 4. Call Gemini structured generation with retrieved statutory evidence
    llm_passages = _fused_to_llm_passages(retrieval.final_evidence)
    generator = llm_service or GeminiService(cfg)
    try:
        llm_payload, used_model = generator.generate_answer(cleaned_question, llm_passages)
    except GeminiNotConfiguredError as exc:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question, activity_at=now)
        closest_models = _closest_to_schema(select_closest_sections(retrieval, settings=cfg))
        msg = (
            "Answer generation is unavailable because GEMINI_API_KEY is not configured on the backend. "
            "Retrieved statutory evidence is shown alongside."
        )
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text=msg,
            answerable=False,
            model_name=None,
            retrieval_metadata_json=json.dumps(
                retrieval_meta
                | {
                    "closest_section_ids": [c.section_id for c in closest_models],
                    "closest_sections": [c.model_dump() for c in closest_models],
                }
            ),
            status="llm_not_configured",
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            thread_id=resolved_thread,
            answerable=False,
            answer=msg,
            claims=[],
            citations=[],
            evidence=evidence_models,
            refusal_reason=str(exc),
            refusal_message=msg,
            closest_sections=closest_models,
            retrieval=retrieval_meta,
            processing={
                "status": "llm_not_configured",
                "citation_validation": "skipped",
                "gemini_configured": False,
            },
            created_at=now,
        )
    except GeminiGenerationError as exc:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question, activity_at=now)
        closest_models = _closest_to_schema(select_closest_sections(retrieval, settings=cfg))
        msg = "Gemini answer generation failed. Retrieved statutory evidence remains inspectable."
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text=msg,
            answerable=False,
            model_name=cfg.gemini_model,
            retrieval_metadata_json=json.dumps(
                retrieval_meta
                | {
                    "closest_section_ids": [c.section_id for c in closest_models],
                    "closest_sections": [c.model_dump() for c in closest_models],
                }
            ),
            status=REFUSAL_GENERATION_UNAVAILABLE,
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            thread_id=resolved_thread,
            answerable=False,
            answer=msg,
            claims=[],
            citations=[],
            evidence=evidence_models,
            refusal_reason=str(exc),
            refusal_message=msg,
            closest_sections=closest_models,
            retrieval=retrieval_meta,
            processing={
                "status": "generation_error",
                "citation_validation": "skipped",
                "gemini_configured": True,
                "model": cfg.gemini_model,
            },
            created_at=now,
        )

    # 5. Verify citations & claims against SQLite truth and retrieved evidence
    retrieved_section_ids = {c.section_id for c in retrieval.final_evidence}
    chunk_by_section: dict[str, str | None] = {}
    for c in retrieval.final_evidence:
        if c.section_id not in chunk_by_section:
            chunk_by_section[c.section_id] = c.chunk_id

    candidate_ids: list[str] = [cit.section_id for cit in llm_payload.citations]
    for claim in llm_payload.claims:
        candidate_ids.extend(claim.citation_ids)

    candidates = [
        CitationCandidate(
            section_id=cid,
            chunk_id=chunk_by_section.get(cid),
        )
        for cid in candidate_ids
    ]
    retrieved_chunk_ids = {c.chunk_id for c in retrieval.final_evidence if c.chunk_id}
    verified_results = verify_citations(
        session=session,
        candidates=candidates,
        retrieved_section_ids=retrieved_section_ids,
        retrieved_chunk_ids=retrieved_chunk_ids if retrieved_chunk_ids else None,
    )

    valid_citations = [res for res in verified_results if res.is_valid]
    valid_section_set = {res.section_id for res in valid_citations}
    rejected_citations = [
        {"section_id": res.section_id, "status": res.verification_status, "reason": res.rejection_reason}
        for res in verified_results
        if not res.is_valid
    ]

    claim_checks = verify_claims_support(
        [(c.text, c.citation_ids) for c in llm_payload.claims],
        valid_section_ids=valid_section_set,
    )
    verified_claims = [
        ClaimResponse(
            text=cc.text,
            citation_ids=cc.citation_ids,
            supported=cc.supported,
        )
        for cc in claim_checks
    ]

    # Enforce citation integrity: if LLM marked answerable=True but zero valid citations survived
    # (or all claims failed verification), downgrade to citation_validation_failed refusal.
    final_answerable = llm_payload.answerable
    refusal_reason: str | None = llm_payload.refusal_reason
    refusal_message: str | None = None
    closest_models: list[ClosestSectionResponse] = []
    answer_text = llm_payload.answer
    citation_validation_status = "passed"

    if not llm_payload.answerable:
        final_status = "insufficient_evidence"
        refusal_reason = refusal_reason or "insufficient_evidence"
        refusal_message = answer_text
        closest_models = _closest_to_schema(select_closest_sections(retrieval, settings=cfg))
        citation_validation_status = "not_applicable"
    elif not valid_citations or (verified_claims and not any(c.supported for c in verified_claims)):
        final_answerable = False
        final_status = REFUSAL_CITATION_VALIDATION_FAILED
        refusal_reason = REFUSAL_CITATION_VALIDATION_FAILED
        refusal_message = (
            "The generated response could not be verified against stored statutory citations "
            "and was withheld to prevent unsupported legal claims."
        )
        answer_text = refusal_message
        closest_models = _closest_to_schema(select_closest_sections(retrieval, settings=cfg))
        citation_validation_status = "failed"
    else:
        final_status = "completed"
        if rejected_citations:
            citation_validation_status = "filtered_invalid_citations"

    # 6. Persist Answer and ONLY verified Citation / AnswerClaim rows
    answer_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    resolved_thread = _ensure_thread(session, thread_id, cleaned_question, activity_at=now)

    answer_row = Answer(
        id=answer_id,
        thread_id=resolved_thread,
        question=cleaned_question,
        answer_text=answer_text,
        answerable=final_answerable,
        model_name=used_model,
        retrieval_metadata_json=json.dumps(
            retrieval_meta
            | {
                "rejected_citations": rejected_citations,
                "citation_validation": citation_validation_status,
                "closest_section_ids": [c.section_id for c in closest_models],
                "closest_sections": [c.model_dump() for c in closest_models],
            }
        ),
        status=final_status,
        created_at=now,
    )
    session.add(answer_row)
    session.flush()

    citation_responses: list[CitationResponse] = []
    if final_answerable:
        for order, vc in enumerate(valid_citations, start=1):
            session.add(
                Citation(
                    id=str(uuid.uuid4()),
                    answer_id=answer_id,
                    section_id=vc.section_id,
                    chunk_id=vc.chunk_id,
                    citation_order=order,
                    cited_text=vc.excerpt,
                    page_start=vc.page_start,
                    page_end=vc.page_end,
                    verification_status=vc.verification_status,
                    created_at=now,
                )
            )
            citation_responses.append(
                CitationResponse(
                    section_id=vc.section_id,
                    document_id=vc.document_id or "",
                    document_title=vc.document_title or "",
                    provision_number=vc.provision_number or "",
                    heading=vc.heading,
                    page_start=vc.page_start,
                    page_end=vc.page_end,
                    official_url=vc.official_url,
                    verification_status=vc.verification_status,
                    excerpt=vc.excerpt,
                    chunk_id=vc.chunk_id,
                    canonical_citation=vc.canonical_citation,
                )
            )

        for claim_order, claim_item in enumerate(verified_claims, start=1):
            claim_id = str(uuid.uuid4())
            session.add(
                AnswerClaim(
                    id=claim_id,
                    answer_id=answer_id,
                    claim_order=claim_order,
                    text=claim_item.text,
                    supported=claim_item.supported,
                    created_at=now,
                )
            )
            session.flush()
            seen_claim_sections: set[str] = set()
            cit_order = 0
            for sec_id in claim_item.citation_ids:
                if sec_id not in valid_section_set or sec_id in seen_claim_sections:
                    continue
                seen_claim_sections.add(sec_id)
                cit_order += 1
                session.add(
                    AnswerClaimCitation(
                        id=str(uuid.uuid4()),
                        claim_id=claim_id,
                        section_id=sec_id,
                        citation_order=cit_order,
                        created_at=now,
                    )
                )

    session.commit()

    return ResearchResponse(
        answer_id=answer_id,
        thread_id=resolved_thread,
        answerable=final_answerable,
        answer=answer_text,
        claims=verified_claims if final_answerable else [],
        citations=citation_responses,
        evidence=evidence_models,
        refusal_reason=refusal_reason,
        refusal_message=refusal_message,
        closest_sections=closest_models,
        retrieval=retrieval_meta,
        processing={
            "status": final_status,
            "model": used_model,
            "gemini_configured": True,
            "citation_validation": citation_validation_status,
            "verified_citation_count": len(citation_responses),
            "rejected_citations": rejected_citations,
        },
        created_at=now,
    )
