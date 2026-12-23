from __future__ import annotations

import hashlib
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener
import uuid

import pymupdf
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import PROJECT_ROOT, Settings, get_settings
from app.database.models import Chunk, Citation, Document, PageExtraction, Section, User, utc_now
from app.services.ingestion.chunker import chunk_provisions
from app.services.ingestion.download_service import is_official_host, validate_pdf
from app.services.ingestion.html_extractor import extract_sanitized_html_pages
from app.services.ingestion.pdf_extractor import PdfExtractionResult, extract_pdf_pages
from app.services.ingestion.section_parser import ParsedProvision, parse_document_provisions
from app.services.retrieval.fts_index_manager import sync_fts_in_transaction
from app.services.retrieval import vector_index_manager

_ALLOWED_PDF_MIMES = {"application/pdf", "application/x-pdf", "application/octet-stream", ""}
_ALLOWED_HTML_MIMES = {"text/html", "application/xhtml+xml", "text/plain", "application/octet-stream", ""}
_VALID_DOC_TYPES = {"act", "rules", "regulation", "notification", "circular", "guideline", "order"}


class CustomIngestionError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _assert_safe_official_https_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise CustomIngestionError(
            "invalid_url_scheme",
            "URL imports must use HTTPS (`https://`).",
            422,
        )
    if parsed.username or parsed.password:
        raise CustomIngestionError("invalid_url_credentials", "URLs must not embed credentials.", 422)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not is_official_host(host):
        raise CustomIngestionError(
            "untrusted_url_host",
            f"Host '{host or 'unknown'}' is not an approved official government domain (.gov.in / .nic.in).",
            422,
        )

    # SSRF protection: resolve DNS and reject any private, loopback, link-local, or reserved IP
    try:
        addr_info = socket.getaddrinfo(host, parsed.port or 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise CustomIngestionError(
            "url_dns_resolution_failed",
            f"Could not resolve official host '{host}': {exc}",
            422,
        ) from exc

    if not addr_info:
        raise CustomIngestionError("url_dns_resolution_failed", f"No network address resolved for '{host}'.", 422)

    for family, _socktype, _proto, _canonname, sockaddr in addr_info:
        ip_str = sockaddr[0]
        ip_obj = ipaddress.ip_address(ip_str)
        if not ip_obj.is_global:
            raise CustomIngestionError(
                "ssrf_blocked_ip",
                f"Blocked access to non-public IP address resolved for '{host}'.",
                422,
            )

    return cleaned


class _StrictOfficialRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _assert_safe_official_https_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch_official_url_bytes(url: str, *, max_bytes: int, timeout_s: float = 20.0) -> tuple[bytes, str]:
    _assert_safe_official_https_url(url)
    try:
        import truststore

        ssl_ctx = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        ssl_ctx = ssl.create_default_context()

    opener = build_opener(
        HTTPSHandler(context=ssl_ctx),
        _StrictOfficialRedirectHandler(),
    )
    request = Request(url, headers={"User-Agent": "NIYAM-Legal-Research-Importer/1.0"})
    try:
        with opener.open(request, timeout=timeout_s) as resp:
            final_url = resp.geturl()
            _assert_safe_official_https_url(final_url)
            content_type = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            total = 0
            chunks: list[bytes] = []
            while True:
                buf = resp.read(65_536)
                if not buf:
                    break
                total += len(buf)
                if total > max_bytes:
                    raise CustomIngestionError(
                        "remote_file_too_large",
                        f"Remote document exceeds maximum allowed size of {max_bytes} bytes.",
                        413,
                    )
                chunks.append(buf)
            return b"".join(chunks), content_type
    except CustomIngestionError:
        raise
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        raise CustomIngestionError(
            "url_download_failed",
            f"Official URL fetch failed cleanly: {exc}",
            502,
        ) from exc


def _build_short_title(title: str) -> str:
    cleaned = " ".join(title.strip().split())
    if len(cleaned) <= 48:
        return cleaned
    return f"{cleaned[:45].rstrip()}..."


def _normalize_doc_metadata(
    *,
    title: str,
    document_type: str,
    year: int,
    jurisdiction: str,
    issuing_authority: str,
    official_url: str | None,
) -> tuple[str, str, int, str, str, str]:
    clean_title = " ".join(title.strip().split())
    if not clean_title or len(clean_title) > 350:
        raise CustomIngestionError("invalid_title", "Document title must be 1-350 characters.", 422)

    clean_type = document_type.strip().lower()
    if clean_type not in _VALID_DOC_TYPES:
        raise CustomIngestionError(
            "invalid_document_type",
            f"Unsupported document_type '{document_type}'. Allowed: {', '.join(sorted(_VALID_DOC_TYPES))}.",
            422,
        )
    if year < 1850 or year > 2100:
        raise CustomIngestionError("invalid_year", "Year must be between 1850 and 2100.", 422)

    clean_jur = " ".join(jurisdiction.strip().split()) or "India"
    clean_auth = " ".join(issuing_authority.strip().split()) or "User Uploaded Legal Source"
    clean_url = (official_url or "").strip()
    if clean_url:
        parsed = urlparse(clean_url)
        if parsed.scheme not in {"http", "https"}:
            raise CustomIngestionError("invalid_source_url", "Source URL must use http or https.", 422)
    else:
        clean_url = "local://uploaded-document"
    return clean_title, clean_type, year, clean_jur[:120], clean_auth[:240], clean_url


def _detect_format_and_validate(
    *,
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
    max_bytes: int,
) -> tuple[str, str]:
    if len(raw_bytes) < 40:
        raise CustomIngestionError("empty_or_tiny_file", "Uploaded file is empty or too small.", 422)
    if len(raw_bytes) > max_bytes:
        raise CustomIngestionError(
            "file_too_large",
            f"Uploaded file exceeds maximum size of {max_bytes} bytes.",
            413,
        )

    base_name = Path(filename or "").name
    if not base_name or ".." in (filename or "") or "/" in (filename or "").replace("\\", "/").rstrip("/") and Path(filename).is_absolute():
        pass
    ext = Path(base_name).suffix.lower()
    mime = (content_type or "").split(";")[0].strip().lower()

    if ext == ".pdf":
        if mime not in _ALLOWED_PDF_MIMES:
            raise CustomIngestionError(
                "invalid_mime_type",
                f"MIME type '{mime}' does not match .pdf extension.",
                422,
            )
        if raw_bytes[:5] != b"%PDF-":
            raise CustomIngestionError("invalid_pdf_signature", "File does not start with valid %PDF- magic bytes.", 422)
        try:
            with pymupdf.open(stream=raw_bytes, filetype="pdf") as pdf_doc:
                if pdf_doc.is_encrypted or len(pdf_doc) == 0:
                    raise CustomIngestionError(
                        "encrypted_or_empty_pdf",
                        "PDF is encrypted or contains zero pages.",
                        422,
                    )
        except CustomIngestionError:
            raise
        except (pymupdf.FileDataError, RuntimeError) as exc:
            raise CustomIngestionError("corrupt_pdf", f"Malformed or unreadable PDF structure: {exc}", 422) from exc
        return "pdf", mime or "application/pdf"

    if ext in {".html", ".htm"}:
        if mime not in _ALLOWED_HTML_MIMES:
            raise CustomIngestionError(
                "invalid_mime_type",
                f"MIME type '{mime}' does not match .html extension.",
                422,
            )
        return "html", mime or "text/html"

    raise CustomIngestionError(
        "unsupported_file_extension",
        f"Unsupported file extension '{ext or 'none'}'. Only .pdf, .html, and .htm files are accepted.",
        422,
    )


def _fallback_uncertain_provisions(document_id: str, extraction: PdfExtractionResult) -> list[ParsedProvision]:
    """
    Create honest, clearly flagged `needs_review` structural sections when uploaded text
    does not use numbered Indian statutory markers. Never invents fake section numbers.
    """
    fallback: list[ParsedProvision] = []
    for page in extraction.pages:
        text = page.normalized_text.strip()
        if not text:
            continue
        first_line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
        heading = first_line[:140] if first_line else f"Extracted block (page {page.page_number})"
        prov_num = f"P{page.page_number}"
        sec_id = f"{document_id}_{prov_num}"
        fallback.append(
            ParsedProvision(
                id=sec_id,
                document_id=document_id,
                provision_type="clause",
                provision_number=prov_num,
                heading=heading,
                part_name=None,
                chapter_name="Unstructured / Needs Review",
                hierarchy_path=f"Page {page.page_number}",
                full_text=text,
                page_start=page.page_number,
                page_end=page.page_number,
                parse_confidence=0.42,
                parse_status="needs_review",
                warnings=["No numbered statutory sections detected; grouped by page/block and marked needs_review."],
                text_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )
    return fallback


def _run_document_processing_pipeline(
    *,
    session: Session,
    doc: Document,
    stored_path: Path,
    settings: Settings,
    pre_warnings: list[str] | None = None,
) -> Document:
    doc.extraction_status = "processing"
    doc.ingestion_status = "processing"
    session.flush()

    warnings: list[str] = list(pre_warnings or [])
    if doc.source_format == "pdf":
        validate_pdf(stored_path)
        extraction = extract_pdf_pages(document_id=doc.id, pdf_path=stored_path)
    elif doc.source_format == "html":
        raw_html = stored_path.read_bytes()
        extraction, _sanitized = extract_sanitized_html_pages(
            raw_html,
            document_id=doc.id,
            file_path=str(stored_path),
        )
    else:
        raise CustomIngestionError("unsupported_format", f"Unsupported source format '{doc.source_format}'.", 422)

    warnings.extend(extraction.warnings)
    if extraction.extracted_pages + extraction.review_pages == 0:
        doc.extraction_status = "failed"
        doc.ingestion_status = "failed"
        doc.warnings_json = json.dumps(warnings + ["Document contained zero extractable text."])
        session.commit()
        raise CustomIngestionError("no_extractable_text", "No readable text could be extracted from the document.", 422)

    parse_res = parse_document_provisions(
        document_id=doc.id,
        extraction=extraction,
        document_type=("rules" if doc.document_type in {"rules", "regulation"} else doc.document_type),
    )
    provisions = list(parse_res.provisions)
    warnings.extend(parse_res.diagnostics.warnings)

    had_fallback_uncertain = False
    if not provisions:
        provisions = _fallback_uncertain_provisions(doc.id, extraction)
        had_fallback_uncertain = True
        warnings.append(
            "Standard statutory section/rule numbering not detected; persisted page blocks marked needs_review."
        )

    if not provisions:
        doc.extraction_status = "failed"
        doc.ingestion_status = "failed"
        doc.warnings_json = json.dumps(warnings)
        session.commit()
        raise CustomIngestionError("zero_provisions", "Document could not be segmented into readable provisions.", 422)

    chunks = chunk_provisions(provisions)

    # Clear prior extracted rows only when retrying an uploaded document cleanly
    existing_chunk_ids = list(
        session.scalars(select(Chunk.id).where(Chunk.document_id == doc.id)).all()
    )
    session.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    session.execute(delete(Section).where(Section.document_id == doc.id))
    session.execute(delete(PageExtraction).where(PageExtraction.document_id == doc.id))
    session.flush()

    for page in extraction.pages:
        session.add(
            PageExtraction(
                id=f"{doc.id}_P{page.page_number:04d}",
                document_id=doc.id,
                page_number=page.page_number,
                text=page.original_text,
                normalized_text=page.normalized_text,
                character_count=page.character_count,
                extraction_status=page.extraction_status,
                warnings_json=json.dumps(page.warnings),
                content_hash=page.content_hash,
            )
        )

    for prov in provisions:
        session.add(
            Section(
                id=prov.id,
                document_id=doc.id,
                parent_section_id=None,
                provision_type=prov.provision_type,
                provision_number=prov.provision_number,
                heading=prov.heading,
                full_text=prov.full_text,
                part_name=prov.part_name,
                chapter_name=prov.chapter_name,
                hierarchy_path=prov.hierarchy_path,
                page_start=prov.page_start,
                page_end=prov.page_end,
                parse_status=prov.parse_status,
                parse_confidence=prov.parse_confidence,
                warnings_json=json.dumps(prov.warnings),
                text_hash=prov.text_hash,
            )
        )

    for ch in chunks:
        session.add(
            Chunk(
                id=ch.id,
                document_id=doc.id,
                section_id=ch.section_id,
                chunk_index=ch.chunk_index,
                text=ch.text,
                page_start=ch.page_start,
                page_end=ch.page_end,
                token_count=ch.token_count,
                metadata_json=json.dumps(ch.metadata),
                text_hash=ch.text_hash,
            )
        )

    needs_review_doc = (
        had_fallback_uncertain
        or extraction.review_pages > 0
        or any(p.parse_status != "parsed" for p in provisions)
    )
    doc.page_count = extraction.total_pages
    doc.extraction_status = "needs_review" if extraction.review_pages > 0 else "completed"
    doc.ingestion_status = "needs_review" if needs_review_doc else "completed"
    doc.warnings_json = json.dumps(list(dict.fromkeys(warnings)))
    doc.updated_at = utc_now()

    sync_fts_in_transaction(session)
    session.commit()

    # Best-effort vector sync (degrades gracefully if embedding model/Chroma is unavailable)
    try:
        vec_res = vector_index_manager.sync_vector_index(
            session, force_rebuild=False, settings=settings
        )
        if vec_res.status == "failed" and vec_res.error:
            existing_w = json.loads(doc.warnings_json)
            existing_w.append(f"Vector index pending/degraded: {vec_res.error}")
            doc.warnings_json = json.dumps(existing_w)
            session.commit()
    except Exception:
        pass

    session.refresh(doc)
    return doc


def ingest_uploaded_file(
    *,
    session: Session,
    owner_user: User,
    filename: str,
    content_type: str | None,
    raw_bytes: bytes,
    title: str,
    document_type: str = "act",
    year: int = 2025,
    jurisdiction: str = "India",
    issuing_authority: str = "User Uploaded Legal Source",
    official_url: str | None = None,
    visibility: str = "private",
    settings: Settings | None = None,
) -> Document:
    cfg = settings or get_settings()
    clean_title, clean_type, clean_year, clean_jur, clean_auth, clean_url = _normalize_doc_metadata(
        title=title,
        document_type=document_type,
        year=year,
        jurisdiction=jurisdiction,
        issuing_authority=issuing_authority,
        official_url=official_url,
    )
    doc_format, norm_mime = _detect_format_and_validate(
        filename=filename,
        content_type=content_type,
        raw_bytes=raw_bytes,
        max_bytes=cfg.max_upload_bytes,
    )
    if visibility not in {"private", "corpus"}:
        raise CustomIngestionError("invalid_visibility", "Visibility must be 'private' or 'corpus'.", 422)
    if visibility == "corpus" and owner_user.role != "administrator":
        visibility = "private"

    sha = hashlib.sha256(raw_bytes).hexdigest()
    dup = session.scalar(
        select(Document).where(
            Document.source_sha256 == sha,
            (Document.uploaded_by_user_id == owner_user.id) | (Document.visibility == "corpus"),
        )
    )
    if dup is not None:
        raise CustomIngestionError(
            "duplicate_document",
            f"An identical document checksum already exists as '{dup.title}' ({dup.id}).",
            409,
        )

    doc_id = f"DOC_{uuid.uuid4().hex[:10].upper()}"
    target_dir = (cfg.upload_dir / doc_id).resolve()
    if cfg.upload_dir.resolve() not in target_dir.parents:
        raise CustomIngestionError("invalid_storage_path", "Invalid resolved upload path.", 400)
    target_dir.mkdir(parents=True, exist_ok=True)
    stored_path = target_dir / f"source.{doc_format}"

    bytes_to_write = raw_bytes
    pre_warnings: list[str] = []
    if doc_format == "html":
        # Validate and store sanitized HTML immediately while keeping sanitization warnings
        first_ext, sanitized_html = extract_sanitized_html_pages(
            raw_bytes, document_id=doc_id, file_path=str(stored_path)
        )
        pre_warnings.extend(first_ext.warnings)
        bytes_to_write = sanitized_html.encode("utf-8")

    stored_path.write_bytes(bytes_to_write)
    try:
        rel_path = str(stored_path.relative_to(PROJECT_ROOT)).replace("\\", "/")
    except ValueError:
        rel_path = str(stored_path)

    now = utc_now()
    doc = Document(
        id=doc_id,
        title=clean_title,
        short_title=_build_short_title(clean_title),
        document_type=clean_type,
        jurisdiction=clean_jur,
        year=clean_year,
        issuing_authority=clean_auth,
        official_url=clean_url,
        source_file_path=rel_path,
        source_sha256=sha,
        source_version=f"Uploaded ({doc_format.upper()})",
        ingestion_status="processing",
        extraction_status="pending",
        warnings_json="[]",
        is_custom_upload=True,
        visibility=visibility,
        uploaded_by_user_id=owner_user.id,
        source_format=doc_format,
        mime_type=norm_mime,
        created_at=now,
        updated_at=now,
    )
    session.add(doc)
    session.flush()

    try:
        return _run_document_processing_pipeline(
            session=session,
            doc=doc,
            stored_path=stored_path,
            settings=cfg,
            pre_warnings=pre_warnings,
        )
    except CustomIngestionError:
        session.rollback()
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        session.rollback()
        if stored_path.exists():
            stored_path.unlink(missing_ok=True)
        raise CustomIngestionError("ingestion_failed", f"Document processing failed: {exc}", 422) from exc


def import_official_url_document(
    *,
    session: Session,
    owner_user: User,
    url: str,
    title: str,
    document_type: str = "act",
    year: int = 2025,
    jurisdiction: str = "India",
    issuing_authority: str = "Official Government Source",
    visibility: str = "private",
    settings: Settings | None = None,
) -> Document:
    cfg = settings or get_settings()
    safe_url = _assert_safe_official_https_url(url)
    raw_bytes, resp_mime = _fetch_official_url_bytes(safe_url, max_bytes=cfg.max_upload_bytes)
    inferred_ext = ".pdf" if (raw_bytes[:5] == b"%PDF-" or "pdf" in resp_mime or safe_url.lower().endswith(".pdf")) else ".html"
    return ingest_uploaded_file(
        session=session,
        owner_user=owner_user,
        filename=f"imported{inferred_ext}",
        content_type=resp_mime,
        raw_bytes=raw_bytes,
        title=title,
        document_type=document_type,
        year=year,
        jurisdiction=jurisdiction,
        issuing_authority=issuing_authority,
        official_url=safe_url,
        visibility=visibility,
        settings=cfg,
    )


def retry_custom_document(
    *,
    session: Session,
    document_id: str,
    acting_user: User,
    settings: Settings | None = None,
) -> Document:
    cfg = settings or get_settings()
    doc = session.get(Document, document_id)
    if doc is None:
        raise CustomIngestionError("document_not_found", f"Document '{document_id}' not found.", 404)
    if not doc.is_custom_upload:
        raise CustomIngestionError("not_custom_upload", "Use /api/ingestion/run for bundled corpus sources.", 400)
    if doc.uploaded_by_user_id != acting_user.id and acting_user.role != "administrator":
        raise CustomIngestionError("document_access_denied", "You do not have permission to retry this document.", 403)
    if not doc.source_file_path:
        raise CustomIngestionError("source_file_missing", "Stored upload file path is missing.", 404)

    stored_path = (PROJECT_ROOT / doc.source_file_path).resolve() if not Path(doc.source_file_path).is_absolute() else Path(doc.source_file_path)
    if not stored_path.exists():
        raise CustomIngestionError("source_file_missing", "Stored upload file no longer exists on disk.", 404)
    return _run_document_processing_pipeline(session=session, doc=doc, stored_path=stored_path, settings=cfg)
