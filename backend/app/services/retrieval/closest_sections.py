from __future__ import annotations

from dataclasses import dataclass, field

from app.config import Settings, get_settings
from app.services.retrieval.fusion import FusedCandidate
from app.services.retrieval.hybrid_retriever import HybridRetrievalResult


@dataclass(frozen=True)
class ClosestSectionSuggestion:
    section_id: str
    document_id: str
    document_title: str
    provision_type: str
    provision_number: str
    heading: str | None
    page_start: int
    page_end: int
    match_channels: list[str] = field(default_factory=list)
    suggestion_only: bool = True
    official_url: str = ""
    reason: str = ""


def select_closest_sections(
    retrieval: HybridRetrievalResult,
    max_suggestions: int = 3,
    settings: Settings | None = None,
) -> list[ClosestSectionSuggestion]:
    """
    Select genuinely relevant closest provisions for user inspection when a query is refused.
    Never forces irrelevant suggestions when retrieval scores fall below empirical thresholds.
    """
    cfg = settings or get_settings()
    if not retrieval.all_fused_candidates:
        return []

    seen_sections: set[str] = set()
    suggestions: list[ClosestSectionSuggestion] = []

    for cand in retrieval.all_fused_candidates:
        if cand.section_id in seen_sections:
            continue

        # Relevance filter: only suggest if semantic similarity or lexical/exact hit clears minimum threshold
        has_exact = cand.exact_rank is not None
        has_lex = cand.max_lexical_score is not None and cand.max_lexical_score >= cfg.min_top_lexical_score
        has_sem = (
            cand.max_semantic_similarity is not None
            and cand.max_semantic_similarity >= cfg.closest_section_min_similarity
        )

        if not (has_exact or has_lex or has_sem):
            continue

        seen_sections.add(cand.section_id)
        channels = list(cand.contributing_channels)
        reason_parts: list[str] = []
        if has_exact:
            reason_parts.append("matched statutory identifier")
        if has_lex:
            reason_parts.append("keyword/FTS5 overlap")
        if has_sem and cand.max_semantic_similarity is not None:
            reason_parts.append(f"semantic similarity ({cand.max_semantic_similarity:.2f})")

        suggestions.append(
            ClosestSectionSuggestion(
                section_id=cand.section_id,
                document_id=cand.document_id,
                document_title=cand.document_title,
                provision_type=cand.provision_type,
                provision_number=cand.provision_number,
                heading=cand.heading,
                page_start=cand.page_start,
                page_end=cand.page_end,
                match_channels=channels,
                suggestion_only=True,
                official_url=cand.official_url,
                reason="; ".join(reason_parts) or "closest indexed provision",
            )
        )
        if len(suggestions) >= max_suggestions:
            break

    return suggestions
