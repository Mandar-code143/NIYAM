from __future__ import annotations

import hashlib
from pathlib import Path

from bs4 import BeautifulSoup, Comment

from app.services.ingestion.pdf_extractor import (
    ExtractedBlock,
    ExtractedPage,
    PdfExtractionResult,
    normalize_legal_text,
)

_DANGEROUS_TAGS = (
    "script",
    "style",
    "noscript",
    "iframe",
    "object",
    "embed",
    "svg",
    "form",
    "input",
    "button",
    "textarea",
    "select",
    "meta",
    "link",
    "base",
)
_BLOCK_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre", "tr", "div")


def extract_sanitized_html_pages(
    raw_bytes: bytes,
    *,
    document_id: str,
    file_path: str = "",
) -> tuple[PdfExtractionResult, str]:
    """
    Sanitize untrusted HTML (stripping scripts, event handlers, embeds, and unsafe URIs)
    and extract structured text blocks into PdfExtractionResult pages.
    Returns (PdfExtractionResult, sanitized_html_string).
    """
    if not raw_bytes or not raw_bytes.strip():
        raise ValueError("Uploaded HTML file is empty.")
    if b"\x00" in raw_bytes[:4096]:
        raise ValueError("Uploaded file contains binary NUL bytes and is not valid HTML.")
    if raw_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("File has a PDF header; upload it as a .pdf document instead of HTML.")

    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    lowered = decoded.lower()
    if "<html" not in lowered and "<body" not in lowered and "<p" not in lowered and "<div" not in lowered and "<h1" not in lowered and "<h2" not in lowered and "<section" not in lowered and "<article" not in lowered:
        raise ValueError("File does not appear to contain structured HTML markup.")

    soup = BeautifulSoup(decoded, "lxml")
    warnings: list[str] = []
    removed_tag_count = 0
    removed_attr_count = 0

    for comment in soup.find_all(string=lambda text: isinstance(text, Comment)):
        comment.extract()

    for tag_name in _DANGEROUS_TAGS:
        for tag in soup.find_all(tag_name):
            removed_tag_count += 1
            tag.decompose()

    for tag in soup.find_all(True):
        attrs = dict(tag.attrs)
        for attr_name, attr_val in attrs.items():
            aname = attr_name.lower()
            if aname.startswith("on"):
                del tag.attrs[attr_name]
                removed_attr_count += 1
                continue
            if aname in {"href", "src", "action", "formaction", "xlink:href", "data"}:
                val_str = (
                    " ".join(attr_val).strip().lower()
                    if isinstance(attr_val, list)
                    else str(attr_val).strip().lower()
                )
                if val_str.startswith(("javascript:", "vbscript:", "data:")):
                    del tag.attrs[attr_name]
                    removed_attr_count += 1

    if removed_tag_count > 0 or removed_attr_count > 0:
        warnings.append(
            f"Sanitized untrusted HTML: stripped {removed_tag_count} active/embedded tag(s) "
            f"and {removed_attr_count} unsafe attribute(s)."
        )

    root = soup.body or soup
    lines: list[str] = []
    seen_line_blocks: set[str] = set()

    # Walk leaf-ish block elements without duplicating parent container text
    for el in root.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "blockquote", "pre", "tr"]):
        if el.name in {"p", "div"} and el.find(["p", "li", "h1", "h2", "h3", "h4"]):
            continue
        text = " ".join(el.get_text(" ", strip=True).split())
        if not text:
            continue
        if el.name in {"h1", "h2", "h3"}:
            lines.append(text)
        elif text not in seen_line_blocks or len(text) > 80:
            lines.append(text)
            seen_line_blocks.add(text)

    if not lines:
        fallback_text = normalize_legal_text(root.get_text("\n", strip=True))
        lines = [ln.strip() for ln in fallback_text.splitlines() if ln.strip()]

    full_clean = normalize_legal_text("\n".join(lines))
    if len(full_clean) < 40:
        raise ValueError("HTML document yielded insufficient readable statutory/legal text after sanitization.")

    # Partition into bounded virtual pages (~4500 chars) so provenance stays finite and deterministic
    pages: list[ExtractedPage] = []
    current_lines: list[str] = []
    current_len = 0
    page_num = 1
    for line in full_clean.splitlines():
        if current_lines and current_len + len(line) + 1 > 4_500:
            page_text = "\n".join(current_lines).strip()
            blocks = [
                ExtractedBlock(72.0, float(idx * 14), 520.0, float(idx * 14 + 12), ln)
                for idx, ln in enumerate(current_lines, start=1)
            ]
            pages.append(
                ExtractedPage(
                    document_id=document_id,
                    page_number=page_num,
                    original_text=page_text,
                    normalized_text=page_text,
                    character_count=len(page_text),
                    extraction_status="extracted",
                    warnings=list(warnings) if page_num == 1 else [],
                    content_hash=hashlib.sha256(page_text.encode("utf-8")).hexdigest(),
                    page_width=595.0,
                    page_height=842.0,
                    rotation=0,
                    blocks=blocks,
                )
            )
            page_num += 1
            current_lines = []
            current_len = 0
        current_lines.append(line)
        current_len += len(line) + 1

    if current_lines:
        page_text = "\n".join(current_lines).strip()
        blocks = [
            ExtractedBlock(72.0, float(idx * 14), 520.0, float(idx * 14 + 12), ln)
            for idx, ln in enumerate(current_lines, start=1)
        ]
        pages.append(
            ExtractedPage(
                document_id=document_id,
                page_number=page_num,
                original_text=page_text,
                normalized_text=page_text,
                character_count=len(page_text),
                extraction_status="extracted",
                warnings=list(warnings) if page_num == 1 else [],
                content_hash=hashlib.sha256(page_text.encode("utf-8")).hexdigest(),
                page_width=595.0,
                page_height=842.0,
                rotation=0,
                blocks=blocks,
            )
        )

    result = PdfExtractionResult(
        document_id=document_id,
        file_path=str(Path(file_path)) if file_path else "",
        total_pages=len(pages),
        extracted_pages=len(pages),
        review_pages=0,
        empty_pages=0,
        failed_pages=0,
        pages=pages,
        warnings=warnings,
    )
    return result, str(soup)
