from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.models import Answer, Citation, Thread
from app.database.schemas import (
    CitationResponse,
    ClaimResponse,
    EvidenceResponse,
    ResearchResponse,
)
from app.services.citation_verifier import CitationCandidate, verify_citations
from app.services.generation.gemini_service import (
    GeminiGenerationError,
    GeminiNotConfiguredError,
    GeminiService,
    LLMGenerator,
)
from app.services.retrieval.basic_retriever import RetrievedPassage, retrieve_provisions

_OUT_OF_DOMAIN_RE = re.compile(
    r"\b(?:recipe|weather|cricket score|horoscope|astrology|stock price|bitcoin|movie review)\b",
    re.IGNORECASE,
)


def _ensure_thread(session: Session, thread_id: str | None, question: str) -> str | None:
    if not thread_id:
        return None
    existing = session.get(Thread, thread_id)
    if existing is not None:
        return existing.id
    thread = Thread(
        id=thread_id,
        title=question.strip()[:120] or "Research session",
        metadata_json=json.dumps({"created_via": "research_pipeline"}),
    )
    session.add(thread)
    session.flush()
    return thread.id


def _passages_to_evidence_schema(passages: list[RetrievedPassage]) -> list[EvidenceResponse]:
    return [
        EvidenceResponse(
            section_id=p.section_id,
            document_id=p.document_id,
            provision_number=p.provision_number,
            heading=p.heading,
            text=p.text,
            page_start=p.page_start,
            page_end=p.page_end,
            score=p.score,
            retrieval_method=p.retrieval_method,
        )
        for p in passages
    ]


def run_research_query(
    session: Session,
    question: str,
    thread_id: str | None = None,
    document_id: str | None = None,
    llm_service: LLMGenerator | None = None,
    settings: Settings | None = None,
) -> ResearchResponse:
    """Execute the complete Day 1 legal research pipeline end-to-end."""
    cfg = settings or get_settings()
    cleaned_question = question.strip()
    if not cleaned_question:
        raise ValueError("Question must not be empty")
    if len(cleaned_question) > cfg.max_question_chars:
        raise ValueError(f"Question exceeds maximum length of {cfg.max_question_chars} characters")

    # 1. Domain screening (conservative: only refuse obvious off-topic queries if no statutory terms appear)
    has_statutory_terms = bool(
        re.search(
            r"\b(?:section|rule|act|dpdp|spdi|data|privacy|consent|fiduciary|intermediary|security|breach|penalty|43a|66|79|schedule)\b",
            cleaned_question,
            re.IGNORECASE,
        )
    )
    if _OUT_OF_DOMAIN_RE.search(cleaned_question) and not has_statutory_terms:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question)
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text="This question appears outside the scope of Indian IT and data protection statutory law.",
            answerable=False,
            model_name=None,
            retrieval_metadata_json=json.dumps({"screened_out": True}),
            status="out_of_scope",
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            answerable=False,
            answer=answer_row.answer_text,
            claims=[],
            citations=[],
            evidence=[],
            refusal_reason="Out of domain: NIYAM covers Indian IT Act, 2000, IT SPDI Rules, 2011, DPDP Act, 2023, and DPDP Rules, 2025.",
            retrieval={"recognized_identifiers": [], "methods_used": [], "evidence_count": 0},
            processing={"status": "out_of_scope", "gemini_configured": bool(cfg.gemini_api_key)},
            created_at=now,
        )

    # 2. Retrieve actual stored provisions from SQLite corpus
    retrieval = retrieve_provisions(
        session=session,
        query=cleaned_question,
        document_id=document_id,
        limit=cfg.max_retrieval_results,
    )
    evidence_models = _passages_to_evidence_schema(retrieval.passages)
    retrieval_meta = {
        "recognized_identifiers": retrieval.recognized_identifiers,
        "document_filter": retrieval.document_filter,
        "methods_used": retrieval.methods_used,
        "evidence_count": len(retrieval.passages),
    }

    if not retrieval.passages:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question)
        msg = (
            "No matching statutory provisions were found in the indexed corpus for this query. "
            "Verify that the four official legal documents have been ingested or refine your section/keyword query."
        )
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text=msg,
            answerable=False,
            model_name=None,
            retrieval_metadata_json=json.dumps(retrieval_meta),
            status="no_evidence",
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            answerable=False,
            answer=msg,
            claims=[],
            citations=[],
            evidence=[],
            refusal_reason="No matching statutory evidence in corpus",
            retrieval=retrieval_meta,
            processing={"status": "no_evidence", "gemini_configured": bool(cfg.gemini_api_key)},
            created_at=now,
        )

    # 3. Call Gemini structured generation
    generator = llm_service or GeminiService(cfg)
    try:
        llm_payload, used_model = generator.generate_answer(cleaned_question, retrieval.passages)
    except GeminiNotConfiguredError as exc:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question)
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text="Answer generation is unavailable because GEMINI_API_KEY is not configured on the backend. Retrieved statutory evidence is shown alongside.",
            answerable=False,
            model_name=None,
            retrieval_metadata_json=json.dumps(retrieval_meta),
            status="llm_not_configured",
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            answerable=False,
            answer=answer_row.answer_text,
            claims=[],
            citations=[],
            evidence=evidence_models,
            refusal_reason=str(exc),
            retrieval=retrieval_meta,
            processing={"status": "llm_not_configured", "gemini_configured": False},
            created_at=now,
        )
    except GeminiGenerationError as exc:
        answer_id = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        resolved_thread = _ensure_thread(session, thread_id, cleaned_question)
        answer_row = Answer(
            id=answer_id,
            thread_id=resolved_thread,
            question=cleaned_question,
            answer_text="Gemini answer generation failed. Retrieved statutory evidence remains inspectable.",
            answerable=False,
            model_name=cfg.gemini_model,
            retrieval_metadata_json=json.dumps(retrieval_meta),
            status="generation_error",
            created_at=now,
        )
        session.add(answer_row)
        session.commit()
        return ResearchResponse(
            answer_id=answer_id,
            answerable=False,
            answer=answer_row.answer_text,
            claims=[],
            citations=[],
            evidence=evidence_models,
            refusal_reason=str(exc),
            retrieval=retrieval_meta,
            processing={"status": "generation_error", "gemini_configured": True, "model": cfg.gemini_model},
            created_at=now,
        )

    # 4. Verify every cited section ID against the DB and retrieved context
    retrieved_ids = {p.section_id for p in retrieval.passages}
    candidate_ids: list[str] = [c.section_id for c in llm_payload.citations]
    for claim in llm_payload.claims:
        candidate_ids.extend(claim.citation_ids)

    candidates = [CitationCandidate(section_id=cid) for cid in candidate_ids]
    verified_results = verify_citations(session, candidates, retrieved_section_ids=retrieved_ids)

    valid_citations = [res for res in verified_results if res.is_valid]
    valid_section_set = {res.section_id for res in valid_citations}
    rejected_citations = [
        {"section_id": res.section_id, "status": res.verification_status, "reason": res.rejection_reason}
        for res in verified_results
        if not res.is_valid
    ]

    # Filter claim citation_ids to verified references only
    verified_claims: list[ClaimResponse] = []
    for claim in llm_payload.claims:
        kept_ids = [cid for cid in claim.citation_ids if cid in valid_section_set]
        verified_claims.append(ClaimResponse(text=claim.text, citation_ids=kept_ids))

    # 5. Persist Answer and ONLY verified Citation rows
    answer_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    resolved_thread = _ensure_thread(session, thread_id, cleaned_question)
    final_status = "completed" if llm_payload.answerable else "insufficient_evidence"

    answer_row = Answer(
        id=answer_id,
        thread_id=resolved_thread,
        question=cleaned_question,
        answer_text=llm_payload.answer,
        answerable=llm_payload.answerable,
        model_name=used_model,
        retrieval_metadata_json=json.dumps(retrieval_meta | {"rejected_citations": rejected_citations}),
        status=final_status,
        created_at=now,
    )
    session.add(answer_row)
    session.flush()

    citation_responses: list[CitationResponse] = []
    for order, vc in enumerate(valid_citations, start=1):
        session.add(
            Citation(
                id=str(uuid.uuid4()),
                answer_id=answer_id,
                section_id=vc.section_id,
                chunk_id=None,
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
            )
        )

    session.commit()

    return ResearchResponse(
        answer_id=answer_id,
        answerable=llm_payload.answerable,
        answer=llm_payload.answer,
        claims=verified_claims,
        citations=citation_responses,
        evidence=evidence_models,
        refusal_reason=llm_payload.refusal_reason,
        retrieval=retrieval_meta,
        processing={
            "status": final_status,
            "model": used_model,
            "gemini_configured": True,
            "verified_citation_count": len(valid_citations),
            "rejected_citations": rejected_citations,
        },
        created_at=now,
    )
