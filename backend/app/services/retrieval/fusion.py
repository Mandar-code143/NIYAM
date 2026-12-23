from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RetrievalCandidate:
    candidate_id: str
    chunk_id: str | None
    section_id: str
    document_id: str
    document_title: str
    provision_type: str
    provision_number: str
    heading: str | None
    text: str
    page_start: int
    page_end: int
    retrieval_method: str  # "exact_identifier" | "fts5" | "lexical_fallback" | "semantic"
    channel_rank: int
    raw_score: float | None
    similarity: float | None
    official_url: str
    granularity: str = "chunk"  # "chunk" | "provision"


@dataclass(frozen=True)
class FusedCandidate:
    candidate_id: str
    chunk_id: str | None
    section_id: str
    document_id: str
    document_title: str
    provision_type: str
    provision_number: str
    heading: str | None
    text: str
    page_start: int
    page_end: int
    official_url: str
    granularity: str
    rrf_score: float
    fused_rank: int
    contributing_channels: list[str] = field(default_factory=list)
    channel_ranks: dict[str, int] = field(default_factory=dict)
    exact_rank: int | None = None
    lexical_rank: int | None = None
    semantic_rank: int | None = None
    max_lexical_score: float | None = None
    max_semantic_similarity: float | None = None


def _deduplicate_channel(candidates: list[RetrievalCandidate]) -> list[RetrievalCandidate]:
    """Keep the earliest (best-ranked) occurrence per canonical candidate_id within one channel."""
    seen: set[str] = set()
    ordered: list[RetrievalCandidate] = []
    for cand in sorted(candidates, key=lambda c: (c.channel_rank, c.candidate_id)):
        if cand.candidate_id in seen:
            continue
        seen.add(cand.candidate_id)
        ordered.append(cand)
    return ordered


def fuse_rrf(
    channel_results: dict[str, list[RetrievalCandidate]],
    rrf_k: int = 60,
    channel_weights: dict[str, float] | None = None,
    max_results: int = 8,
    max_chunks_per_section: int = 2,
) -> tuple[list[FusedCandidate], list[FusedCandidate]]:
    """
    Combine ranked candidates across channels via weighted Reciprocal Rank Fusion:
      RRF(d) = sum_c weight(c) / (k + rank_c(d))   where rank_c(d) starts at 1.

    Returns (final_diverse_candidates, all_fused_candidates).
    """
    if rrf_k <= 0:
        raise ValueError("rrf_k must be a positive integer")

    weights = channel_weights or {
        "exact_identifier": 3.0,
        "lexical": 1.0,
        "semantic": 1.0,
    }

    accum_score: dict[str, float] = {}
    best_sample: dict[str, RetrievalCandidate] = {}
    channel_ranks_by_id: dict[str, dict[str, int]] = {}
    channels_by_id: dict[str, list[str]] = {}
    exact_ranks: dict[str, int] = {}
    lexical_ranks: dict[str, int] = {}
    semantic_ranks: dict[str, int] = {}
    max_lex_scores: dict[str, float] = {}
    max_sem_sims: dict[str, float] = {}

    for channel_name, raw_list in channel_results.items():
        if not raw_list:
            continue
        weight = float(weights.get(channel_name, 1.0))
        if weight <= 0:
            continue

        deduped = _deduplicate_channel(raw_list)
        for rank_idx, cand in enumerate(deduped, start=1):
            cid = cand.candidate_id
            accum_score[cid] = accum_score.get(cid, 0.0) + (weight / (rrf_k + rank_idx))

            # Prefer chunk-level text/metadata when available
            if cid not in best_sample or (best_sample[cid].granularity == "provision" and cand.granularity == "chunk"):
                best_sample[cid] = cand

            c_ranks = channel_ranks_by_id.setdefault(cid, {})
            c_ranks[channel_name] = rank_idx

            ch_list = channels_by_id.setdefault(cid, [])
            method_label = cand.retrieval_method
            if method_label not in ch_list:
                ch_list.append(method_label)

            if channel_name == "exact_identifier":
                exact_ranks[cid] = min(exact_ranks.get(cid, rank_idx), rank_idx)
            elif channel_name == "lexical":
                lexical_ranks[cid] = min(lexical_ranks.get(cid, rank_idx), rank_idx)
                if cand.raw_score is not None:
                    prev = max_lex_scores.get(cid)
                    max_lex_scores[cid] = max(prev, cand.raw_score) if prev is not None else cand.raw_score
            elif channel_name == "semantic":
                semantic_ranks[cid] = min(semantic_ranks.get(cid, rank_idx), rank_idx)
                if cand.similarity is not None:
                    prev = max_sem_sims.get(cid)
                    max_sem_sims[cid] = max(prev, cand.similarity) if prev is not None else cand.similarity

    if not accum_score:
        return [], []

    # Deterministic sorting: highest RRF score, exact-match priority, lowest best channel rank, stable ID
    def sort_key(cid: str) -> tuple[object, ...]:
        cand = best_sample[cid]
        best_rank = min(channel_ranks_by_id[cid].values())
        has_exact = 0 if cid in exact_ranks else 1
        return (
            -round(accum_score[cid], 10),
            has_exact,
            best_rank,
            cand.document_id,
            cand.page_start,
            cid,
        )

    ordered_ids = sorted(accum_score.keys(), key=sort_key)

    all_fused: list[FusedCandidate] = []
    for fused_rank, cid in enumerate(ordered_ids, start=1):
        cand = best_sample[cid]
        all_fused.append(
            FusedCandidate(
                candidate_id=cid,
                chunk_id=cand.chunk_id,
                section_id=cand.section_id,
                document_id=cand.document_id,
                document_title=cand.document_title,
                provision_type=cand.provision_type,
                provision_number=cand.provision_number,
                heading=cand.heading,
                text=cand.text,
                page_start=cand.page_start,
                page_end=cand.page_end,
                official_url=cand.official_url,
                granularity=cand.granularity,
                rrf_score=round(accum_score[cid], 6),
                fused_rank=fused_rank,
                contributing_channels=channels_by_id[cid],
                channel_ranks=channel_ranks_by_id[cid],
                exact_rank=exact_ranks.get(cid),
                lexical_rank=lexical_ranks.get(cid),
                semantic_rank=semantic_ranks.get(cid),
                max_lexical_score=max_lex_scores.get(cid),
                max_semantic_similarity=max_sem_sims.get(cid),
            )
        )

    # Apply parent-section diversity policy without discarding distinct multi-chunk evidence
    if max_chunks_per_section <= 0:
        return all_fused[:max_results], all_fused

    diverse: list[FusedCandidate] = []
    per_section_counts: dict[str, int] = {}
    for item in all_fused:
        cnt = per_section_counts.get(item.section_id, 0)
        if cnt >= max_chunks_per_section:
            continue
        per_section_counts[item.section_id] = cnt + 1
        diverse.append(item)
        if len(diverse) >= max_results:
            break

    return diverse, all_fused
