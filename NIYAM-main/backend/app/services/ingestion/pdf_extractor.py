from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf


@dataclass(frozen=True)
class ExtractedBlock:
    x0: float
    y0: float
    x1: float
    y1: float
    text: str


@dataclass(frozen=True)
class ExtractedPage:
    document_id: str
    page_number: int
    original_text: str
    normalized_text: str
    character_count: int
    extraction_status: str  # "extracted" | "needs_review" | "empty" | "failed"
    warnings: list[str] = field(default_factory=list)
    content_hash: str = ""
    page_width: float = 0.0
    page_height: float = 0.0
    rotation: int = 0
    blocks: list[ExtractedBlock] = field(default_factory=list)


@dataclass(frozen=True)
class PdfExtractionResult:
    document_id: str
    file_path: str
    total_pages: int
    extracted_pages: int
    review_pages: int
    empty_pages: int
    failed_pages: int
    pages: list[ExtractedPage]
    warnings: list[str] = field(default_factory=list)


_HYPHEN_BREAK_RE = re.compile(r"([A-Za-z]{2,})-\n([a-z]{2,})")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def normalize_legal_text(text: str) -> str:
    """Normalize PDF page text for search without altering legal identifiers or punctuation."""
    if not text:
        return ""
    cleaned = unicodedata.normalize("NFKC", text)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = _CONTROL_CHAR_RE.sub("", cleaned)
    # Rejoin hyphenated words split across PDF lines (e.g. "infor-\nmation" -> "information")
    cleaned = _HYPHEN_BREAK_RE.sub(r"\1\2", cleaned)
    lines = [_MULTI_SPACE_RE.sub(" ", line).strip() for line in cleaned.split("\n")]
    joined = "\n".join(lines)
    joined = _MULTI_NEWLINE_RE.sub("\n\n", joined)
    return joined.strip()


def _devanagari_ratio(text: str) -> float:
    alpha_chars = [ch for ch in text if ch.isalpha()]
    if not alpha_chars:
        return 0.0
    deva_count = sum(1 for ch in alpha_chars if "\u0900" <= ch <= "\u097f")
    return deva_count / len(alpha_chars)


def _extract_blocks(page: pymupdf.Page) -> list[ExtractedBlock]:
    raw_blocks = page.get_text("blocks") or []
    result: list[ExtractedBlock] = []
    for item in raw_blocks:
        # PyMuPDF block tuple: (x0, y0, x1, y1, text, block_no, block_type)
        if len(item) >= 7 and item[6] != 0:
            continue
        text = str(item[4] or "")
        if text.strip():
            result.append(
                ExtractedBlock(
                    x0=float(item[0]),
                    y0=float(item[1]),
                    x1=float(item[2]),
                    y1=float(item[3]),
                    text=text,
                )
            )
    return result


def extract_pdf_pages(document_id: str, pdf_path: Path) -> PdfExtractionResult:
    """Extract text page-by-page from a statutory PDF while preserving page boundaries."""
    if not pdf_path.is_file():
        raise ValueError(f"PDF file does not exist: {pdf_path}")

    with pdf_path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise ValueError(f"File '{pdf_path}' does not have a valid %PDF- header")

    try:
        doc = pymupdf.open(pdf_path)
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise ValueError(f"Could not open PDF '{pdf_path}': {exc}") from exc

    if doc.is_encrypted or len(doc) == 0:
        doc.close()
        raise ValueError(f"PDF '{pdf_path}' is encrypted or contains zero pages")

    pages: list[ExtractedPage] = []
    doc_warnings: list[str] = []
    extracted_count = 0
    review_count = 0
    empty_count = 0
    failed_count = 0

    try:
        total_pages = len(doc)
        for index in range(total_pages):
            page_num = index + 1
            page = doc[index]
            warnings: list[str] = []
            try:
                original_text = page.get_text("text") or ""
                blocks = _extract_blocks(page)

                if not original_text.strip() and blocks:
                    original_text = "\n".join(b.text.strip() for b in sorted(blocks, key=lambda b: (round(b.y0, 1), round(b.x0, 1))))
                    warnings.append("Primary text stream empty; recovered text from layout blocks")

                normalized = normalize_legal_text(original_text)
                char_count = len(normalized)
                content_hash = hashlib.sha256(original_text.encode("utf-8", errors="replace")).hexdigest()

                if page.rotation != 0:
                    warnings.append(f"Page has rotation {page.rotation} degrees")

                if char_count == 0:
                    has_images = len(page.get_images()) > 0
                    if has_images:
                        status = "needs_review"
                        warnings.append("Image-only or scanned page with no extractable text")
                        review_count += 1
                    else:
                        status = "empty"
                        warnings.append("Empty page with no extractable text")
                        empty_count += 1
                else:
                    replacement_count = original_text.count("\ufffd")
                    if replacement_count > 3 and replacement_count / max(len(original_text), 1) > 0.02:
                        status = "needs_review"
                        warnings.append(f"High replacement character count ({replacement_count}); font encoding may be degraded")
                        review_count += 1
                    elif char_count < 30:
                        status = "needs_review"
                        warnings.append(f"Very low extracted character count ({char_count})")
                        review_count += 1
                    else:
                        status = "extracted"
                        extracted_count += 1

                    deva_ratio = _devanagari_ratio(normalized)
                    if deva_ratio > 0.30:
                        warnings.append(
                            f"Page is predominantly Devanagari script ({deva_ratio:.0%}); bilingual Gazette section"
                        )

                pages.append(
                    ExtractedPage(
                        document_id=document_id,
                        page_number=page_num,
                        original_text=original_text,
                        normalized_text=normalized,
                        character_count=char_count,
                        extraction_status=status,
                        warnings=warnings,
                        content_hash=content_hash,
                        page_width=float(page.rect.width),
                        page_height=float(page.rect.height),
                        rotation=int(page.rotation),
                        blocks=blocks,
                    )
                )
            except Exception as exc:
                failed_count += 1
                msg = f"Page {page_num} extraction failed: {exc}"
                doc_warnings.append(msg)
                pages.append(
                    ExtractedPage(
                        document_id=document_id,
                        page_number=page_num,
                        original_text="",
                        normalized_text="",
                        character_count=0,
                        extraction_status="failed",
                        warnings=[msg],
                        content_hash=hashlib.sha256(b"").hexdigest(),
                    )
                )
    finally:
        doc.close()

    return PdfExtractionResult(
        document_id=document_id,
        file_path=str(pdf_path),
        total_pages=len(pages),
        extracted_pages=extracted_count,
        review_pages=review_count,
        empty_pages=empty_count,
        failed_pages=failed_count,
        pages=pages,
        warnings=doc_warnings,
    )
