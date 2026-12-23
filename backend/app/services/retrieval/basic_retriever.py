from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.database.models import Chunk, Document, Section
from app.services.retrieval.fts_index_manager import get_fts_status


@dataclass(frozen=True)
class RetrievedPassage:
    section_id: str
    document_id: str
    document_title: str
    provision_type: str
    provision_number: str
    heading: str | None
    text: str
    page_start: int
    page_end: int
    score: float
    retrieval_method: str
    official_url: str


@dataclass(frozen=True)
class RetrievalResult:
    query: str
    recognized_identifiers: list[str]
    document_filter: str | None
    methods_used: list[str]
    passages: list[RetrievedPassage]


_EXACT_SECTION_ID_RE = re.compile(
    r"\b((?:IT_ACT_2000|DPDP_ACT_2023|SPDI_RULES_2011|DPDP_RULES_2025)_(?:S|R|SCH)[A-Z0-9_]+)\b",
    re.IGNORECASE,
)
_PROVISION_REF_RE = re.compile(
    r"\b(?:sections?|sec\.?|s\.?|rules?|r\.)\s*(\d+[A-Za-z]{0,2})(?:\(\d+\))?(?:\([a-z]+\))?\b",
    re.IGNORECASE,
)
_BARE_NUM_SUFFIX_RE = re.compile(r"\b(\d{1,3}[A-Z]{1,2})\b")
_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "cover", "covers",
        "deal", "deals", "did", "do", "does", "explain", "for", "from", "how",
        "in", "is", "it", "law", "meaning", "of", "on", "or", "provision",
        "provisions", "regarding", "relevant", "rule", "rules", "section",
        "sections", "the", "to", "under", "what", "when", "where", "which",
        "who", "with", "about", "act", "india", "indian",
    }
)


def _is_statutory_year(token: str) -> bool:
    return token.isdigit() and len(token) == 4 and 1900 <= int(token) <= 2100


def extract_legal_identifiers(query: str) -> list[str]:
    """Extract normalized section/rule identifiers (e.g. '43A', '66A', '3', 'IT_ACT_2000_S43A')."""
    found: list[str] = []
    seen: set[str] = set()

    for match in _EXACT_SECTION_ID_RE.finditer(query):
        ident = match.group(1).upper()
        if ident not in seen:
            seen.add(ident)
            found.append(ident)

    for match in _PROVISION_REF_RE.finditer(query):
        num = match.group(1).upper()
        if _is_statutory_year(num):
            continue
        if num not in seen:
            seen.add(num)
            found.append(num)

    for match in _BARE_NUM_SUFFIX_RE.finditer(query):
        num = match.group(1).upper()
        if _is_statutory_year(num):
            continue
        if num not in seen:
            seen.add(num)
            found.append(num)

    return found


def infer_document_hints(query: str) -> list[str]:
    q = query.lower()
    hints: list[str] = []
    if any(tok in q for tok in ("it act", "information technology act", "2000")):
        hints.append("IT_ACT_2000")
    if any(tok in q for tok in ("spdi", "sensitive personal data", "2011 rules", "it rules 2011", "reasonable security practices")):
        hints.append("SPDI_RULES_2011")
    if any(tok in q for tok in ("dpdp act", "digital personal data protection act", "2023")):
        hints.append("DPDP_ACT_2023")
    if any(tok in q for tok in ("dpdp rules", "2025 rules", "dpdp rules 2025")):
        hints.append("DPDP_RULES_2025")
    return hints


def _tokenize(query: str) -> list[str]:
    tokens = re.findall(r"[A-Za-z0-9]{2,}", query.lower())
    return [tok for tok in tokens if tok not in _STOPWORDS]


def _is_fts5_ready(session: Session, table_name: str = "sections_fts") -> bool:
    """Read-only check verifying FTS5 table exists and is synchronized with SQLite."""
    status = get_fts_status(session)
    if not status.fts5_available or not status.in_sync:
        return False
    if table_name == "chunks_fts":
        return status.chunks_indexed > 0
    return status.sections_indexed > 0


def _fts5_search(
    session: Session,
    tokens: list[str],
    document_id: str | None,
    limit: int,
) -> list[tuple[str, float]]:
    if not tokens:
        return []
    clean_tokens = [tok.replace('"', "") for tok in tokens[:10] if tok.replace('"', "")]
    if not clean_tokens:
        return []

    def _run_fts(match_expr: str) -> list[tuple[str, float]]:
        sql = (
            "SELECT section_id, bm25(sections_fts, 4.0, 2.5, 1.0) AS rank_score "
            "FROM sections_fts WHERE sections_fts MATCH :q "
        )
        params: dict[str, object] = {"q": match_expr, "limit": limit}
        if document_id:
            sql += "AND document_id = :doc_id "
            params["doc_id"] = document_id
        sql += "ORDER BY rank_score LIMIT :limit"
        rows = session.execute(text(sql), params).fetchall()
        out: list[tuple[str, float]] = []
        for row in rows:
            raw = abs(float(row[1]))
            normalized_score = min(0.84, round(0.35 + (raw / (raw + 5.0)) * 0.49, 4))
            out.append((str(row[0]), normalized_score))
        return out

    # Prefer conjunctive (AND) matches first so multi-word legal concepts rank highest.
    seen: dict[str, float] = {}
    if len(clean_tokens) > 1:
        and_expr = " AND ".join(f'"{tok}"' for tok in clean_tokens)
        for sec_id, score in _run_fts(and_expr):
            seen[sec_id] = min(0.86, round(score + 0.06, 4))

    if len(seen) < limit:
        or_expr = " OR ".join(f'"{tok}"' for tok in clean_tokens)
        for sec_id, score in _run_fts(or_expr):
            if sec_id not in seen:
                seen[sec_id] = score

    return sorted(seen.items(), key=lambda item: -item[1])[:limit]


def _lexical_fallback_search(
    sections: list[Section],
    tokens: list[str],
    limit: int,
) -> list[tuple[Section, float]]:
    if not tokens:
        return []
    scored: list[tuple[Section, float]] = []
    token_set = set(tokens)
    for sec in sections:
        heading_l = (sec.heading or "").lower()
        body_l = sec.full_text.lower()
        prov_l = sec.provision_number.lower()

        hits = 0.0
        for tok in token_set:
            if tok == prov_l:
                hits += 3.0
            if tok in heading_l:
                hits += 2.0
            elif tok in body_l:
                hits += 1.0
        if hits > 0:
            max_possible = len(token_set) * 2.0 + 1.0
            score = min(0.84, round(0.25 + min(1.0, hits / max_possible) * 0.59, 4))
            scored.append((sec, score))
    scored.sort(key=lambda item: (-item[1], item[0].page_start, item[0].id))
    return scored[:limit]


def retrieve_provisions(
    session: Session,
    query: str,
    document_id: str | None = None,
    limit: int = 8,
) -> RetrievalResult:
    """Retrieve stored statutory provisions using exact identifier matching + FTS5/lexical search."""
    cleaned_query = query.strip()
    if not cleaned_query:
        return RetrievalResult(
            query=cleaned_query,
            recognized_identifiers=[],
            document_filter=document_id,
            methods_used=[],
            passages=[],
        )

    identifiers = extract_legal_identifiers(cleaned_query)
    doc_hints = [document_id] if document_id else infer_document_hints(cleaned_query)

    stmt = select(Section).options(joinedload(Section.document))
    if document_id:
        stmt = stmt.where(Section.document_id == document_id)
    all_sections = list(session.scalars(stmt).all())
    if not all_sections:
        return RetrievalResult(
            query=cleaned_query,
            recognized_identifiers=identifiers,
            document_filter=document_id,
            methods_used=[],
            passages=[],
        )

    sections_by_id = {sec.id: sec for sec in all_sections}
    passages_by_id: dict[str, RetrievedPassage] = {}
    methods_used: list[str] = []

    def add_passage(sec: Section, score: float, method: str) -> None:
        doc: Document = sec.document
        existing = passages_by_id.get(sec.id)
        if existing is not None and existing.score >= score:
            return
        passages_by_id[sec.id] = RetrievedPassage(
            section_id=sec.id,
            document_id=sec.document_id,
            document_title=doc.title,
            provision_type=sec.provision_type,
            provision_number=sec.provision_number,
            heading=sec.heading,
            text=sec.full_text,
            page_start=sec.page_start,
            page_end=sec.page_end,
            score=round(score, 4),
            retrieval_method=method,
            official_url=doc.official_url,
        )
        if method not in methods_used:
            methods_used.append(method)

    # 1. Exact legal identifier lookup
    for ident in identifiers:
        if ident in sections_by_id:
            add_passage(sections_by_id[ident], 1.0, "exact_identifier")
            continue
        for sec in all_sections:
            if sec.provision_number.upper() == ident:
                in_hinted_doc = bool(doc_hints and sec.document_id in doc_hints)
                score = 0.98 if in_hinted_doc else 0.90
                # Slight boost if query says "rule" and provision_type is "rule", or "section" and "section"
                q_lower = cleaned_query.lower()
                if sec.provision_type == "rule" and "rule" in q_lower:
                    score = min(0.99, score + 0.04)
                elif sec.provision_type == "section" and "section" in q_lower:
                    score = min(0.99, score + 0.04)
                add_passage(sec, score, "exact_identifier")

    # 2. Keyword search (read-only SQLite FTS5 with lexical fallback)
    tokens = _tokenize(cleaned_query)
    if tokens:
        used_fts = False
        if _is_fts5_ready(session, "sections_fts"):
            try:
                fts_hits = _fts5_search(session, tokens, document_id=document_id, limit=limit * 2)
                used_fts = True
                for sec_id, base_score in fts_hits:
                    sec = sections_by_id.get(sec_id)
                    if sec is None:
                        continue
                    boosted = base_score + (0.08 if doc_hints and sec.document_id in doc_hints else 0.0)
                    add_passage(sec, min(0.89, boosted), "sqlite_fts5")
            except SQLAlchemyError:
                used_fts = False

        if not used_fts or len(passages_by_id) < limit:
            lex_hits = _lexical_fallback_search(all_sections, tokens, limit=limit * 2)
            for sec, base_score in lex_hits:
                boosted = base_score + (0.08 if doc_hints and sec.document_id in doc_hints else 0.0)
                if sec.id not in passages_by_id:
                    add_passage(sec, min(0.88, boosted), "lexical_fallback")

    ordered = sorted(
        passages_by_id.values(),
        key=lambda p: (-p.score, p.document_id, p.page_start, p.section_id),
    )[:limit]

    return RetrievalResult(
        query=cleaned_query,
        recognized_identifiers=identifiers,
        document_filter=document_id,
        methods_used=methods_used,
        passages=ordered,
    )


def search_chunks_lexical(
    session: Session,
    query: str,
    document_id: str | None = None,
    limit: int = 20,
    force_fallback: bool = False,
) -> tuple[list[tuple[Chunk, float, str]], str]:
    """Read-only chunk-level lexical search using chunks_fts with automatic lexical fallback."""
    tokens = _tokenize(query)
    if not tokens:
        return [], "none"

    if not force_fallback and _is_fts5_ready(session, "chunks_fts"):
        clean_tokens = [tok.replace('"', "") for tok in tokens[:10] if tok.replace('"', "")]
        if clean_tokens:
            try:
                def _run_chunk_fts(match_expr: str) -> list[tuple[str, float]]:
                    sql = (
                        "SELECT chunk_id, bm25(chunks_fts, 4.0, 2.5, 1.0) AS rank_score "
                        "FROM chunks_fts WHERE chunks_fts MATCH :q "
                    )
                    params: dict[str, object] = {"q": match_expr, "limit": limit}
                    if document_id:
                        sql += "AND document_id = :doc_id "
                        params["doc_id"] = document_id
                    sql += "ORDER BY rank_score LIMIT :limit"
                    rows = session.execute(text(sql), params).fetchall()
                    out: list[tuple[str, float]] = []
                    for row in rows:
                        raw = abs(float(row[1]))
                        norm = min(0.84, round(0.35 + (raw / (raw + 5.0)) * 0.49, 4))
                        out.append((str(row[0]), norm))
                    return out

                seen: dict[str, float] = {}
                if len(clean_tokens) > 1:
                    and_expr = " AND ".join(f'"{tok}"' for tok in clean_tokens)
                    for cid, sc in _run_chunk_fts(and_expr):
                        seen[cid] = min(0.88, round(sc + 0.06, 4))
                if len(seen) < limit:
                    or_expr = " OR ".join(f'"{tok}"' for tok in clean_tokens)
                    for cid, sc in _run_chunk_fts(or_expr):
                        if cid not in seen:
                            seen[cid] = sc

                ranked_ids = sorted(seen.items(), key=lambda x: -x[1])[:limit]
                if ranked_ids:
                    chunk_rows = session.scalars(
                        select(Chunk)
                        .options(joinedload(Chunk.section).joinedload(Section.document))
                        .where(Chunk.id.in_([cid for cid, _ in ranked_ids]))
                    ).all()
                    by_id = {c.id: c for c in chunk_rows}
                    results = [
                        (by_id[cid], score, "fts5")
                        for cid, score in ranked_ids
                        if cid in by_id
                    ]
                    return results, "fts5"
                return [], "fts5"
            except SQLAlchemyError:
                pass

    # Pure Python lexical fallback (never mutates DB)
    stmt = select(Chunk).options(joinedload(Chunk.section).joinedload(Section.document))
    if document_id:
        stmt = stmt.where(Chunk.document_id == document_id)
    all_chunks = list(session.scalars(stmt).all())
    if not all_chunks:
        return [], "lexical_fallback"

    token_set = set(tokens)
    scored: list[tuple[Chunk, float, str]] = []
    for ch in all_chunks:
        sec = ch.section
        heading_l = ((sec.heading if sec else "") or "").lower()
        prov_l = (sec.provision_number if sec else "").lower()
        body_l = ch.text.lower()
        hits = 0.0
        for tok in token_set:
            if tok == prov_l:
                hits += 3.0
            if tok in heading_l:
                hits += 2.0
            elif tok in body_l:
                hits += 1.0
        if hits > 0:
            max_possible = len(token_set) * 2.0 + 1.0
            score = min(0.84, round(0.25 + min(1.0, hits / max_possible) * 0.59, 4))
            scored.append((ch, score, "lexical_fallback"))

    scored.sort(key=lambda item: (-item[1], item[0].page_start, item[0].id))
    return scored[:limit], "lexical_fallback"
