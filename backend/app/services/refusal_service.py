from __future__ import annotations

from dataclasses import dataclass, field
import re

from app.config import Settings, get_settings
from app.services.retrieval.closest_sections import (
    ClosestSectionSuggestion,
    select_closest_sections,
)
from app.services.retrieval.hybrid_retriever import HybridRetrievalResult

REFUSAL_OUT_OF_SCOPE = "out_of_scope"
REFUSAL_NO_EVIDENCE = "no_evidence"
REFUSAL_INSUFFICIENT_EVIDENCE = "insufficient_evidence"
REFUSAL_AMBIGUOUS_PROVISION = "ambiguous_provision"
REFUSAL_CITATION_VALIDATION_FAILED = "citation_validation_failed"
REFUSAL_RETRIEVAL_UNAVAILABLE = "retrieval_unavailable"
REFUSAL_GENERATION_UNAVAILABLE = "generation_unavailable"

# Clearly non-IT / non-data-protection legal and non-legal domains
_CLEAR_OUT_OF_SCOPE_RE = re.compile(
    r"\b(?:"
    r"recipe|bake|cooking|weather|cricket|football|horoscope|astrology|movie review|"
    r"stock price|bitcoin|cryptocurrency price|divorce|alimony|child custody|hindu marriage act|"
    r"property partition|ancestral land|landlord|tenant eviction|rent control|"
    r"motor vehicles act|traffic challan|bail under crpc|murder|robbery|"
    r"income tax return|gst filing|medical diagnosis|dosage|prescription"
    r")\b",
    re.IGNORECASE,
)

# Statutory & conceptual terms within Indian IT & data protection law
_IN_DOMAIN_SIGNALS_RE = re.compile(
    r"\b(?:"
    r"information technology|it act|dpdp|spdi|personal data|sensitive personal|"
    r"data fiduciary|data principal|consent manager|intermediary|safe harbour|safe harbor|"
    r"electronic record|electronic signature|digital signature|certifying authority|"
    r"cyber|computer resource|computer system|tampering|identity theft|breach|encryption|"
    r"reasonable security|privacy policy|adjudicating officer|appellate tribunal|cert-in|"
    r"section\s+\d+[a-z]?|rule\s+\d+[a-z]?|schedule"
    r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class EvidenceAssessment:
    sufficient: bool
    refusal_reason: str | None
    refusal_message: str | None
    closest_sections: list[ClosestSectionSuggestion] = field(default_factory=list)
    indicators: dict[str, object] = field(default_factory=dict)


def screen_query_scope(question: str) -> tuple[bool, str | None]:
    """
    Conservative zero-LLM scope check.
    Only rejects queries matching clearly unrelated domains when no IT/data-protection signals appear.
    """
    cleaned = question.strip()
    if _CLEAR_OUT_OF_SCOPE_RE.search(cleaned) and not _IN_DOMAIN_SIGNALS_RE.search(cleaned):
        return (
            False,
            "This query appears to fall outside Indian IT and data protection statutory law "
            "(the indexed IT Act 2000, IT SPDI Rules 2011, IT Intermediary Rules 2021, DPDP Act 2023, DPDP Rules 2025, and related official notifications).",
        )
    return True, None


def assess_evidence_sufficiency(
    question: str,
    retrieval: HybridRetrievalResult,
    settings: Settings | None = None,
) -> EvidenceAssessment:
    """
    Determine whether retrieved statutory passages provide sufficient grounding to call Gemini.
    Uses empirical retrieval indicators (exact match, lexical overlap, cosine similarity) — never
    raw RRF scores as accuracy probabilities.
    """
    cfg = settings or get_settings()

    # 1. Scope screening
    in_scope, scope_msg = screen_query_scope(question)
    if not in_scope:
        return EvidenceAssessment(
            sufficient=False,
            refusal_reason=REFUSAL_OUT_OF_SCOPE,
            refusal_message=scope_msg,
            closest_sections=[],
            indicators={"in_scope": False},
        )

    # 2. No retrieved evidence at all
    if not retrieval.final_evidence:
        return EvidenceAssessment(
            sufficient=False,
            refusal_reason=REFUSAL_NO_EVIDENCE,
            refusal_message=(
                "NIYAM could not identify matching statutory provisions in the indexed corpus for this query."
            ),
            closest_sections=[],
            indicators={"evidence_count": 0},
        )

    # 3. Explicit section/rule identifier requested, but not found anywhere in the corpus
    if retrieval.recognized_identifiers and retrieval.exact_result_count == 0:
        closest = select_closest_sections(retrieval, max_suggestions=3, settings=cfg)
        return EvidenceAssessment(
            sufficient=False,
            refusal_reason=REFUSAL_NO_EVIDENCE,
            refusal_message=(
                f"The requested provision identifier ({', '.join(retrieval.recognized_identifiers)}) "
                "was not found in the indexed Indian IT & DPDP statutory corpus."
            ),
            closest_sections=closest,
            indicators={
                "recognized_identifiers": retrieval.recognized_identifiers,
                "exact_result_count": 0,
            },
        )

    # 4. Ambiguous bare identifier across multiple documents (e.g. "Explain Section 8" with no Act/Rules hint)
    if retrieval.ambiguous_identifier:
        distinct_docs = {c.document_id for c in retrieval.final_evidence if c.exact_rank is not None}
        if len(distinct_docs) > 1:
            all_closest = select_closest_sections(retrieval, max_suggestions=6, settings=cfg)
            closest = [c for c in all_closest if "exact_identifier" in c.match_channels] or all_closest[:4]
            return EvidenceAssessment(
                sufficient=False,
                refusal_reason=REFUSAL_AMBIGUOUS_PROVISION,
                refusal_message=(
                    f"The identifier ({', '.join(retrieval.recognized_identifiers)}) appears in multiple statutory "
                    f"instruments ({', '.join(sorted(distinct_docs))}). Specify the Act or Rules to disambiguate."
                ),
                closest_sections=closest,
                indicators={
                    "ambiguous_identifier": True,
                    "matching_documents": sorted(distinct_docs),
                },
            )

    # 5. Empirical relevance check when no exact identifier matched
    top_lex = max(
        (c.max_lexical_score for c in retrieval.final_evidence if c.max_lexical_score is not None),
        default=0.0,
    )
    top_sem = max(
        (c.max_semantic_similarity for c in retrieval.final_evidence if c.max_semantic_similarity is not None),
        default=0.0,
    )
    has_exact = retrieval.exact_result_count > 0

    indicators = {
        "has_exact_match": has_exact,
        "top_lexical_score": round(top_lex, 4),
        "top_semantic_similarity": round(top_sem, 4),
        "min_lexical_threshold": cfg.min_top_lexical_score,
        "min_semantic_threshold": cfg.min_semantic_similarity_threshold,
        "degraded_mode": retrieval.degraded_mode,
    }

    if not has_exact:
        lex_ok = top_lex >= cfg.min_top_lexical_score
        sem_ok = top_sem >= cfg.min_semantic_similarity_threshold
        if not lex_ok and not sem_ok:
            closest = select_closest_sections(retrieval, max_suggestions=3, settings=cfg)
            return EvidenceAssessment(
                sufficient=False,
                refusal_reason=REFUSAL_INSUFFICIENT_EVIDENCE,
                refusal_message=(
                    "NIYAM could not identify sufficient statutory evidence in the indexed corpus "
                    "to answer this question reliably."
                ),
                closest_sections=closest,
                indicators=indicators,
            )

    return EvidenceAssessment(
        sufficient=True,
        refusal_reason=None,
        refusal_message=None,
        closest_sections=[],
        indicators=indicators,
    )
