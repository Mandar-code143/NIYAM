from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

from app.services.ingestion.pdf_extractor import ExtractedBlock, ExtractedPage, PdfExtractionResult


CONFIDENCE_NOTE = (
    "Parser confidence is a heuristic structural quality indicator (based on heading detection, "
    "marker clarity, and page continuity), not a statistically calibrated accuracy probability."
)

PARSER_PROFILES: dict[str, dict[str, object]] = {
    "IT_ACT_2000": {
        "provision_type": "section",
        "structure": "act",
        "skip_front_matter_until": r"BE\s+it\s+enacted\s+by\s+Parliament",
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": False,
    },
    "DPDP_ACT_2023": {
        "provision_type": "section",
        "structure": "act",
        "skip_front_matter_until": r"CHAPTER\s+I\b",
        "supports_marginal_headings": True,
        "skip_bilingual_hindi": False,
    },
    "SPDI_RULES_2011": {
        "provision_type": "rule",
        "structure": "rules",
        "skip_front_matter_until": r"G\.S\.R\.\s*313\(E\)",
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": False,
    },
    "DPDP_RULES_2025": {
        "provision_type": "rule",
        "structure": "rules",
        "skip_front_matter_until": r"MINISTRY\s+OF\s+ELECTRONICS\s+AND\s+INFORMATION\s+TECHNOLOGY",
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": True,
    },
    "IT_INTERMEDIARY_RULES_2021": {
        "provision_type": "rule",
        "structure": "rules",
        "skip_front_matter_until": r"PART\s+I\b",
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": False,
    },
    "IT_INTERMEDIARY_AMENDMENT_2026": {
        "provision_type": "rule",
        "structure": "rules",
        "skip_front_matter_until": None,
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": True,
    },
    "IT_INTERMEDIARY_CORRIGENDUM_2026": {
        "provision_type": "section",
        "structure": "notification",
        "skip_front_matter_until": r"MINISTRY\s+OF\s+ELECTRONICS\s+AND\s+INFORMATION\s+TECHNOLOGY",
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": True,
    },
    "DPDP_COMMENCEMENT_2025": {
        "provision_type": "section",
        "structure": "act",
        "skip_front_matter_until": r"MINISTRY\s+OF\s+ELECTRONICS\s+AND\s+INFORMATION\s+TECHNOLOGY",
        "supports_marginal_headings": False,
        "skip_bilingual_hindi": True,
    },
}


@dataclass(frozen=True)
class ParsedProvision:
    id: str
    document_id: str
    provision_type: str  # "section" | "rule" | "schedule"
    provision_number: str
    heading: str | None
    part_name: str | None
    chapter_name: str | None
    hierarchy_path: str
    full_text: str
    page_start: int
    page_end: int
    parse_confidence: float
    parse_status: str  # "parsed" | "needs_review"
    warnings: list[str] = field(default_factory=list)
    text_hash: str = ""


@dataclass(frozen=True)
class ParserDiagnostics:
    document_id: str
    total_pages: int
    processed_pages: int
    failed_pages: int
    skipped_pages: list[int]
    extracted_count: int
    duplicate_ids: list[str]
    missing_headings: list[str]
    suspiciously_long: list[str]
    low_confidence: list[str]
    pages_requiring_review: list[int]
    warnings: list[str]
    confidence_note: str = CONFIDENCE_NOTE


@dataclass(frozen=True)
class ParseResult:
    provisions: list[ParsedProvision]
    diagnostics: ParserDiagnostics


_PART_RE = re.compile(r"^(PART\s+[IVXLC]+(?:\s*[-—–:]\s*.*)?)$")
_CHAPTER_RE = re.compile(r"^(CHAPTER\s+[IVXLC0-9]+[A-Z]?)$", re.IGNORECASE)
_SCHEDULE_RE = re.compile(
    r"^(?:\d+\[|\[)?(?:THE\s+)?((?:FIRST|SECOND|THIRD|FOURTH|FIFTH|SIXTH|SEVENTH|EIGHTH|NINTH|TENTH)\s+SCHEDULE)\b"
    r"|^(?:\d+\[|\[)?(THE\s+SCHEDULE)\b",
    re.IGNORECASE,
)

# IndiaCode / Gazette boilerplate filters
_GAZETTE_NOISE_RE = re.compile(
    r"^(?:"
    r"THE\s+GAZETTE\s+OF\s+INDIA\s*:?\s*EXTRAORDINARY.*|"
    r"SEC\.\s*1\]|\[PART\s+II.*|\[?\s*PART\s+II.*|"
    r".*भारत\s+का\s+राजपत्र.*|.*भारत\s+का\s+रािपत्र.*|.*\[भाग\s+II.*|"
    r"IndiaCode|"
    r"REGISTERED\s+NO\..*|REGD\.\s*No\..*|xxxGID[HE]xxx.*|"
    r"\d+\s+GI/\d{4}|"
    r"PUBLISHED\s+BY\s+AUTHORITY|EXTRAORDINARY"
    r")$",
    re.IGNORECASE,
)

_INDIACODE_FOOTNOTE_START_RE = re.compile(
    r"^\d+\.\s*(?:"
    r"Ins\.\s+by|Subs?\.\s+by|Omitted\s+by|Words\s+|The\s+words|The\s+brackets|"
    r"Certain\s+words|Earlier\s+|Now\s+|See\s+|For\s+|w\.e\.f\.|"
    r"Cl\.\s+|S\.\s+|Sch\.\s+|\d+(?:st|nd|rd|th)\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
    r")",
    re.IGNORECASE,
)

# Provision marker patterns
_ACT_INLINE_START_RE = re.compile(
    r"^(?:\d+\[)?(\d+[A-Z]{0,2})\.\s*([A-Za-z\[].+?)\s*(?:\.[—–-]{1,2}|[—–]{1,2}|\s-\s)\s*(.*)$"
)
_ACT_OMITTED_START_RE = re.compile(
    r"^(?:\d+\[)?(\d+[A-Z]{0,2})\.\s*(\[?(?:Omitted|Repealed)\.?\]?\.?.*)$",
    re.IGNORECASE,
)
_ACT_MARGINAL_START_RE = re.compile(r"^(\d+[A-Z]{0,2})\.\s*(?:\(\d+\)|[A-Z“\"\[])(.*)$")
_RULE_KEYWORD_START_RE = re.compile(
    r"^(?:Rule|Section|RULE|SECTION)\s+(\d+[A-Z]{0,2})\s*(?:[:.\-—–]+\s*(.*))?$",
)
_RULE_SUBRULE_COLON_START_RE = re.compile(
    r"^(?:\d+\[)?(\d+[A-Z]{0,2})\.\s*\(1\)\s+([A-Z][^:]{2,120}):\s*"
)
_RULE_INLINE_START_RE = re.compile(
    r"^(\d+[A-Z]{0,2})\.\s*([A-Za-z\[].+?)\s*(?:\.[—–-]{1,2}|[—–-]{1,2})\s*(.*)$"
)


def _split_num_suffix(prov_num: str) -> tuple[int, str]:
    match = re.match(r"^(\d+)([A-Za-z]*)$", prov_num.strip())
    if not match:
        return (0, prov_num)
    return (int(match.group(1)), match.group(2).upper())


def _is_monotonic_candidate(candidate: str, last_num: str | None) -> bool:
    if last_num is None:
        return _split_num_suffix(candidate)[0] <= 200
    cand_int, cand_suf = _split_num_suffix(candidate)
    prev_int, prev_suf = _split_num_suffix(last_num)
    if cand_int < prev_int:
        return False
    if cand_int == prev_int and cand_suf <= prev_suf:
        return False
    # Prevent sudden wild jump from e.g. Section 4 to year "2000" or "2023"
    if cand_int - prev_int > 100:
        return False
    return True


def _devanagari_ratio(text: str) -> float:
    alpha_chars = [ch for ch in text if ch.isalpha()]
    if not alpha_chars:
        return 0.0
    deva = sum(1 for ch in alpha_chars if "\u0900" <= ch <= "\u097f")
    return deva / len(alpha_chars)


def _clean_page_lines(page: ExtractedPage, is_indiacode: bool) -> list[str]:
    raw_lines = page.normalized_text.splitlines()
    # Strip IndiaCode bottom footnote block if present
    cleaned: list[str] = []
    footnote_idx: int | None = None
    if is_indiacode:
        # Look in the bottom 18 lines for footnote start (`1. Ins. by...` / `1. Subs. by...`)
        search_start = max(0, len(raw_lines) - 20)
        for idx in range(search_start, len(raw_lines)):
            stripped = raw_lines[idx].strip()
            if _INDIACODE_FOOTNOTE_START_RE.match(stripped):
                footnote_idx = idx
                break
        if footnote_idx is not None:
            raw_lines = raw_lines[:footnote_idx]

    for idx, line in enumerate(raw_lines):
        s = line.strip()
        if not s:
            if cleaned and cleaned[-1] != "":
                cleaned.append("")
            continue
        if _GAZETTE_NOISE_RE.match(s):
            continue
        # Standalone page numbers at the top or bottom of a page
        if (idx < 5 or idx >= len(raw_lines) - 3) and re.fullmatch(r"\d{1,3}", s):
            continue
        cleaned.append(s)

    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    return cleaned


def _extract_dpdp_act_page_lines_and_margins(
    page: ExtractedPage,
) -> tuple[list[tuple[str, float]], list[tuple[float, str]]]:
    """Separate main body lines (with y0) from marginal heading blocks in Gazette Act PDFs."""
    if not page.blocks:
        return ([(line, float(i * 14)) for i, line in enumerate(_clean_page_lines(page, False))], [])

    body_lines: list[tuple[str, float]] = []
    margins: list[tuple[float, str]] = []

    sorted_blocks = sorted(page.blocks, key=lambda b: (round(b.y0, 1), round(b.x0, 1)))
    for block in sorted_blocks:
        txt = block.text.strip()
        if not txt:
            continue
        # Top running header
        if block.y0 < 82 and block.page_number_header if hasattr(block, "page_number_header") else False:
            continue
        if block.y0 < 82 and (
            "GAZETTE OF INDIA" in txt.upper()
            or "SEC." in txt.upper()
            or "PART II" in txt.upper()
            or re.fullmatch(r"[\d\s]+", txt)
        ):
            continue
        # Bottom Gazette registration footer on page 1
        if block.y0 > 730 and ("PRINTED BY" in txt.upper() or "MGIP" in txt.upper() or "REGISTERED" in txt.upper()):
            continue
        # Hindi Gazette masthead on page 1
        if _devanagari_ratio(txt) > 0.30:
            continue
        if "EXTRAORDINARY" in txt.upper() or "PUBLISHED BY AUTHORITY" in txt.upper() or "xxxGID" in txt:
            continue

        # Marginal side-note column (even pages: x0 < 110; odd pages: x0 > 480)
        is_margin = block.x0 < 110.0 or block.x0 > 480.0
        if is_margin and block.y0 >= 82:
            heading_text = " ".join(part.strip() for part in txt.splitlines() if part.strip())
            if heading_text and not re.fullmatch(r"\d{1,3}", heading_text):
                margins.append((block.y0, heading_text))
            continue

        for offset, line in enumerate(txt.splitlines()):
            s = line.strip()
            if not s:
                continue
            if _GAZETTE_NOISE_RE.match(s):
                continue
            body_lines.append((s, block.y0 + offset * 12.0))

    return body_lines, margins


def _match_marginal_heading(y0: float, margins: list[tuple[float, str]], used: set[int]) -> str | None:
    best_idx: int | None = None
    best_dist = 24.0
    for idx, (my0, _heading) in enumerate(margins):
        if idx in used:
            continue
        dist = abs(my0 - y0)
        if dist <= best_dist:
            best_dist = dist
            best_idx = idx
    if best_idx is not None:
        used.add(best_idx)
        return margins[best_idx][1].rstrip(".")
    return None


def _build_provision_id(document_id: str, provision_type: str, provision_number: str) -> str:
    prefix_map = {"section": "S", "rule": "R", "schedule": "SCH"}
    prefix = prefix_map.get(provision_type, "P")
    clean_num = re.sub(r"[^A-Za-z0-9]+", "_", provision_number.upper()).strip("_")
    return f"{document_id}_{prefix}{clean_num}"


def _build_hierarchy_path(part: str | None, chapter: str | None, prov_type: str, prov_num: str) -> str:
    parts: list[str] = []
    if part:
        parts.append(part)
    if chapter:
        parts.append(chapter)
    label = f"{prov_type.upper()} {prov_num}" if prov_type != "schedule" else prov_num
    parts.append(label)
    return " / ".join(parts)


def parse_document_provisions(
    document_id: str,
    extraction: PdfExtractionResult,
    document_type: str | None = None,
) -> ParseResult:
    """Parse top-level statutory provisions (sections, rules, schedules) from page extractions."""
    profile = PARSER_PROFILES.get(document_id)
    if profile is None:
        inferred_type = "rule" if document_type == "rules" else "section"
        profile = {
            "provision_type": inferred_type,
            "structure": "rules" if inferred_type == "rule" else "act",
            "skip_front_matter_until": None,
            "supports_marginal_headings": False,
            "skip_bilingual_hindi": False,
        }

    default_prov_type = str(profile["provision_type"])
    skip_until_pattern = profile.get("skip_front_matter_until")
    supports_margins = bool(profile.get("supports_marginal_headings"))
    skip_bilingual = bool(profile.get("skip_bilingual_hindi"))
    is_indiacode = document_id in {"IT_ACT_2000", "SPDI_RULES_2011"}

    doc_warnings: list[str] = []
    skipped_pages: list[int] = []
    pages_requiring_review: list[int] = []
    duplicate_ids: list[str] = []
    missing_headings: list[str] = []
    suspiciously_long: list[str] = []
    low_confidence: list[str] = []

    started_body = skip_until_pattern is None
    start_regex = re.compile(str(skip_until_pattern), re.IGNORECASE) if skip_until_pattern else None

    current_part: str | None = None
    current_chapter: str | None = None
    in_schedule = False
    last_top_num: str | None = None
    seen_ids: set[str] = set()

    # Active buffer
    active: dict[str, object] | None = None
    provisions: list[ParsedProvision] = []

    def finalize_active() -> None:
        nonlocal active
        if active is None:
            return
        lines_buf: list[str] = active["lines"]  # type: ignore[assignment]
        full_text = "\n".join(lines_buf).strip()
        if not full_text:
            active = None
            return
        prov_type = str(active["provision_type"])
        prov_num = str(active["provision_number"])
        heading = active["heading"]  # type: ignore[assignment]
        warnings = list(active["warnings"])  # type: ignore[arg-type]
        confidence = float(active["confidence"])  # type: ignore[arg-type]

        if not heading and prov_type != "schedule":
            warnings.append("Heading could not be extracted cleanly")
            confidence = min(confidence, 0.72)

        if len(full_text) > 16_000:
            warnings.append(f"Suspiciously long provision ({len(full_text)} characters); verify boundaries")
            confidence = min(confidence, 0.78)

        prov_id = _build_provision_id(document_id, prov_type, prov_num)
        if prov_id in seen_ids:
            duplicate_ids.append(prov_id)
            warnings.append(f"Duplicate provision identifier detected: {prov_id}")
            confidence = min(confidence, 0.55)
            # Do not emit duplicate top-level records that violate uniqueness
            doc_warnings.append(f"Skipped duplicate provision ID {prov_id} on pages {active['page_start']}-{active['page_end']}")
            active = None
            return

        seen_ids.add(prov_id)
        parse_status = "needs_review" if confidence < 0.75 or any("Duplicate" in w for w in warnings) else "parsed"
        if not heading and prov_type != "schedule":
            missing_headings.append(prov_id)
        if len(full_text) > 16_000:
            suspiciously_long.append(prov_id)
        if confidence < 0.75:
            low_confidence.append(prov_id)

        text_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest()
        provisions.append(
            ParsedProvision(
                id=prov_id,
                document_id=document_id,
                provision_type=prov_type,
                provision_number=prov_num,
                heading=str(heading) if heading else None,
                part_name=active["part_name"],  # type: ignore[arg-type]
                chapter_name=active["chapter_name"],  # type: ignore[arg-type]
                hierarchy_path=_build_hierarchy_path(
                    active["part_name"],  # type: ignore[arg-type]
                    active["chapter_name"],  # type: ignore[arg-type]
                    prov_type,
                    prov_num,
                ),
                full_text=full_text,
                page_start=int(active["page_start"]),  # type: ignore[arg-type]
                page_end=int(active["page_end"]),  # type: ignore[arg-type]
                parse_confidence=round(confidence, 2),
                parse_status=parse_status,
                warnings=warnings,
                text_hash=text_hash,
            )
        )
        active = None

    hindi_skipped_pages: list[int] = []
    processed_pages = 0

    if document_type in {"notification", "amendment_rules"}:
        english_blocks: list[tuple[int, str]] = []
        en_start_re = re.compile(
            str(skip_until_pattern or r"MINISTRY\s+OF\s+ELECTRONICS\s+AND\s+INFORMATION\s+TECHNOLOGY"),
            re.IGNORECASE,
        )
        started_en = False
        for page in extraction.pages:
            if page.extraction_status in {"failed", "needs_review"}:
                pages_requiring_review.append(page.page_number)
            if page.extraction_status == "failed" or page.character_count == 0:
                skipped_pages.append(page.page_number)
                continue

            page_lines = page.normalized_text.splitlines()
            if skip_bilingual:
                if not started_en:
                    start_idx: int | None = None
                    for idx, ln in enumerate(page_lines):
                        if en_start_re.search(ln):
                            start_idx = idx
                            break
                    if start_idx is not None:
                        started_en = True
                        page_lines = page_lines[start_idx:]
                    else:
                        body_sample = "\n".join(page_lines[3:])
                        if _devanagari_ratio(body_sample) > 0.30:
                            hindi_skipped_pages.append(page.page_number)
                            skipped_pages.append(page.page_number)
                            continue
                        started_en = True
                kept_lines = [
                    ln for ln in page_lines
                    if _devanagari_ratio(ln) <= 0.30 and not _GAZETTE_NOISE_RE.match(ln.strip())
                ]
            else:
                kept_lines = [ln for ln in page_lines if not _GAZETTE_NOISE_RE.match(ln.strip())]

            cleaned_page = "\n".join(kept_lines).strip()
            if not cleaned_page:
                skipped_pages.append(page.page_number)
                continue
            processed_pages += 1
            english_blocks.append((page.page_number, cleaned_page))

        if english_blocks:
            joined_text = "\n\n".join(f"[PDF Page {pnum}]\n{txt}" for pnum, txt in english_blocks)
            p_start = english_blocks[0][0]
            p_end = english_blocks[-1][0]
            label = "Full Notification Text" if document_type == "notification" else "Full Amendment Notification Text"
            provisions.append(
                ParsedProvision(
                    id=f"{document_id}_FULL_TEXT",
                    document_id=document_id,
                    provision_type=default_prov_type,
                    provision_number="FULL_TEXT",
                    heading=f"{label} (unsegmented Gazette instrument)",
                    part_name=None,
                    chapter_name=None,
                    hierarchy_path=f"{document_type.upper()} / FULL_TEXT",
                    full_text=joined_text,
                    page_start=p_start,
                    page_end=p_end,
                    parse_confidence=0.60,
                    parse_status="needs_review",
                    warnings=[
                        "Stored as a single searchable English Gazette text unit (no standalone Act/Rule numbering)."
                    ],
                    text_hash=hashlib.sha256(joined_text.encode("utf-8")).hexdigest(),
                )
            )
            if hindi_skipped_pages:
                doc_warnings.append(
                    f"Skipped {len(hindi_skipped_pages)} Hindi-only Gazette pages "
                    f"({hindi_skipped_pages[0]}-{hindi_skipped_pages[-1]}); parsed English statutory text "
                    f"from page {p_start}-{p_end}"
                )
        else:
            doc_warnings.append("Zero statutory provisions extracted; manual parser review required")

        diagnostics = ParserDiagnostics(
            document_id=document_id,
            total_pages=extraction.total_pages,
            processed_pages=processed_pages,
            failed_pages=extraction.failed_pages,
            skipped_pages=skipped_pages,
            extracted_count=len(provisions),
            duplicate_ids=duplicate_ids,
            missing_headings=missing_headings,
            suspiciously_long=suspiciously_long,
            low_confidence=low_confidence,
            pages_requiring_review=sorted(set(pages_requiring_review)),
            warnings=doc_warnings,
        )
        return ParseResult(provisions=provisions, diagnostics=diagnostics)

    for page in extraction.pages:
        if page.extraction_status in {"failed", "needs_review"}:
            pages_requiring_review.append(page.page_number)
        if page.extraction_status == "failed" or page.character_count == 0:
            skipped_pages.append(page.page_number)
            continue

        # Bilingual Gazette filtering (e.g., DPDP Rules 2025 Hindi pp. 1-23 vs English pp. 24-41)
        if skip_bilingual:
            # Exclude the 1-line bilingual running header before checking Devanagari ratio
            body_sample = "\n".join(page.normalized_text.splitlines()[3:])
            if _devanagari_ratio(body_sample) > 0.30:
                hindi_skipped_pages.append(page.page_number)
                skipped_pages.append(page.page_number)
                continue

        if not started_body and start_regex is not None:
            if start_regex.search(page.normalized_text):
                started_body = True
            else:
                skipped_pages.append(page.page_number)
                continue

        processed_pages += 1

        if supports_margins:
            line_entries, margins = _extract_dpdp_act_page_lines_and_margins(page)
            used_margins: set[int] = set()
        else:
            raw_clean = _clean_page_lines(page, is_indiacode=is_indiacode)
            line_entries = [(ln, float(idx)) for idx, ln in enumerate(raw_clean)]
            margins = []
            used_margins = set()

        # Trim everything before start_regex on the first body page if applicable
        if start_regex is not None and len(provisions) == 0 and active is None:
            for idx, (ln, _y) in enumerate(line_entries):
                if start_regex.search(ln):
                    line_entries = line_entries[idx:]
                    break

        i = 0
        while i < len(line_entries):
            line, y0 = line_entries[i]
            if not line:
                if active is not None:
                    active["lines"].append("")  # type: ignore[attr-defined]
                    active["page_end"] = page.page_number
                i += 1
                continue

            # Check Part / Chapter headings
            if _PART_RE.match(line):
                current_part = line
                i += 1
                continue

            chap_m = _CHAPTER_RE.match(line)
            if chap_m:
                chap_label = chap_m.group(1).upper()
                # Check if next line is an ALL-CAPS chapter title
                if i + 1 < len(line_entries) and line_entries[i + 1][0].isupper() and len(line_entries[i + 1][0]) > 2:
                    chap_title = line_entries[i + 1][0]
                    if not _SCHEDULE_RE.match(chap_title):
                        chap_label = f"{chap_label} - {chap_title}"
                        i += 1
                current_chapter = chap_label
                i += 1
                continue

            # Check Schedule headings
            sched_m = _SCHEDULE_RE.match(line)
            if sched_m:
                raw_sched_title = (sched_m.group(1) or sched_m.group(2) or "").strip()
                if raw_sched_title.isupper():
                    finalize_active()
                    in_schedule = True
                    sched_title = f"THE {raw_sched_title}" if "THE " in line.upper().split("SCHEDULE")[0] else raw_sched_title
                    heading_line: str | None = None
                    if i + 1 < len(line_entries) and not re.match(r"^\d+\.", line_entries[i + 1][0]):
                        heading_line = line_entries[i + 1][0]
                    active = {
                        "provision_type": "schedule",
                        "provision_number": sched_title,
                        "heading": heading_line,
                        "part_name": current_part,
                        "chapter_name": None,
                        "lines": [line],
                        "page_start": page.page_number,
                        "page_end": page.page_number,
                        "confidence": 0.9,
                        "warnings": [],
                    }
                    i += 1
                    continue

            # Once inside a Schedule, do not interpret numbered list items as top-level sections/rules
            if in_schedule:
                if active is not None:
                    active["lines"].append(line)  # type: ignore[attr-defined]
                    active["page_end"] = page.page_number
                i += 1
                continue

            # Try matching a top-level section or rule
            matched_num: str | None = None
            matched_heading: str | None = None
            matched_conf = 0.94
            lines_consumed = 1

            if supports_margins:
                m = _ACT_MARGINAL_START_RE.match(line)
                if m and _is_monotonic_candidate(m.group(1), last_top_num):
                    matched_num = m.group(1)
                    matched_heading = _match_marginal_heading(y0, margins, used_margins)
                    if not matched_heading:
                        matched_conf = 0.78
            else:
                # 1. Explicit "Section X:" or "Rule X:" format (e.g., unit tests or explicit headings)
                m_kw = _RULE_KEYWORD_START_RE.match(line)
                m_sub1 = _RULE_SUBRULE_COLON_START_RE.match(line)
                if m_kw and _is_monotonic_candidate(m_kw.group(1), last_top_num):
                    matched_num = m_kw.group(1)
                    matched_heading = (m_kw.group(2) or "").strip() or None
                    matched_conf = 0.92
                elif m_sub1 and _is_monotonic_candidate(m_sub1.group(1), last_top_num):
                    matched_num = m_sub1.group(1)
                    matched_heading = m_sub1.group(2).strip().rstrip(".")
                    matched_conf = 0.93
                else:
                    # 2. Inline Gazette / IndiaCode format: `43A. Heading.–Body` or `66A. [Omitted.]`
                    m_om = _ACT_OMITTED_START_RE.match(line)
                    m_in = _ACT_INLINE_START_RE.match(line)
                    if m_om and _is_monotonic_candidate(m_om.group(1), last_top_num):
                        matched_num = m_om.group(1)
                        matched_heading = "[Omitted]"
                        matched_conf = 0.93
                    elif m_in and _is_monotonic_candidate(m_in.group(1), last_top_num):
                        cand_head = re.sub(r"^\d+\[", "", m_in.group(2)).strip()
                        # Guard against subclauses/false positives where "heading" is too long or lowercase
                        if len(cand_head) <= 220 and (cand_head[:1].isupper() or cand_head.startswith("[")):
                            matched_num = m_in.group(1)
                            matched_heading = cand_head.rstrip(".")
                            matched_conf = 0.95
                    else:
                        # 3. Check 2-line wrapped heading before `.–` / `.-` / `.—`
                        m_head_start = re.match(r"^(?:\d+\[)?(\d+[A-Z]{0,2})\.\s*(.*)$", line)
                        if (
                            m_head_start
                            and _is_monotonic_candidate(m_head_start.group(1), last_top_num)
                            and i + 1 < len(line_entries)
                        ):
                            combined = f"{line} {line_entries[i + 1][0]}".strip()
                            m_comb = _ACT_INLINE_START_RE.match(combined)
                            if m_comb and len(m_comb.group(2)) <= 240:
                                matched_num = m_comb.group(1)
                                matched_heading = re.sub(r"^\d+\[", "", m_comb.group(2)).strip().rstrip(".")
                                matched_conf = 0.90
                                lines_consumed = 2
                            elif i + 2 < len(line_entries):
                                combined3 = f"{combined} {line_entries[i + 2][0]}".strip()
                                m_comb3 = _ACT_INLINE_START_RE.match(combined3)
                                if m_comb3 and len(m_comb3.group(2)) <= 260:
                                    matched_num = m_comb3.group(1)
                                    matched_heading = re.sub(r"^\d+\[", "", m_comb3.group(2)).strip().rstrip(".")
                                    matched_conf = 0.87
                                    lines_consumed = 3

            if matched_num is not None:
                finalize_active()
                last_top_num = matched_num
                prov_lines = [line_entries[i + k][0] for k in range(lines_consumed)]
                active = {
                    "provision_type": default_prov_type,
                    "provision_number": matched_num,
                    "heading": matched_heading,
                    "part_name": current_part,
                    "chapter_name": current_chapter,
                    "lines": prov_lines,
                    "page_start": page.page_number,
                    "page_end": page.page_number,
                    "confidence": matched_conf,
                    "warnings": [],
                }
                i += lines_consumed
                continue

            if active is not None:
                active["lines"].append(line)  # type: ignore[attr-defined]
                active["page_end"] = page.page_number
            i += 1

    finalize_active()

    if hindi_skipped_pages:
        doc_warnings.append(
            f"Skipped {len(hindi_skipped_pages)} Hindi Gazette pages ({hindi_skipped_pages[0]}-{hindi_skipped_pages[-1]}); "
            "parsed English statutory text"
        )
    if skipped_pages and not hindi_skipped_pages:
        doc_warnings.append(f"Skipped front-matter/empty pages: {skipped_pages}")
    if not provisions and document_type in {"notification", "amendment_rules"}:
        english_pages = [
            page for page in extraction.pages
            if page.page_number not in skipped_pages and page.character_count > 0
        ]
        if english_pages:
            joined_text = "\n\n".join(
                f"[PDF Page {p.page_number}]\n{p.normalized_text.strip()}"
                for p in english_pages
                if p.normalized_text.strip()
            )
            if joined_text:
                p_start = min(p.page_number for p in english_pages)
                p_end = max(p.page_number for p in english_pages)
                label = "Full Notification Text" if document_type == "notification" else "Full Amendment Notification Text"
                provisions.append(
                    ParsedProvision(
                        id=f"{document_id}_FULL_TEXT",
                        document_id=document_id,
                        provision_type=default_prov_type,
                        provision_number="FULL_TEXT",
                        heading=f"{label} (unsegmented Gazette instrument)",
                        part_name=None,
                        chapter_name=None,
                        hierarchy_path=f"{document_type.upper()} / FULL_TEXT",
                        full_text=joined_text,
                        page_start=p_start,
                        page_end=p_end,
                        parse_confidence=0.60,
                        parse_status="needs_review",
                        warnings=[
                            "Stored as a single searchable English Gazette text unit (no standalone Act/Rule numbering)."
                        ],
                        text_hash=hashlib.sha256(joined_text.encode("utf-8")).hexdigest(),
                    )
                )
    elif not provisions:
        doc_warnings.append("Zero statutory provisions extracted; manual parser review required")

    diagnostics = ParserDiagnostics(
        document_id=document_id,
        total_pages=extraction.total_pages,
        processed_pages=processed_pages,
        failed_pages=extraction.failed_pages,
        skipped_pages=skipped_pages,
        extracted_count=len(provisions),
        duplicate_ids=duplicate_ids,
        missing_headings=missing_headings,
        suspiciously_long=suspiciously_long,
        low_confidence=low_confidence,
        pages_requiring_review=sorted(set(pages_requiring_review)),
        warnings=doc_warnings,
    )
    return ParseResult(provisions=provisions, diagnostics=diagnostics)
