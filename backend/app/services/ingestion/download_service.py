from __future__ import annotations

import hashlib
import json
import os
import ssl
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

import pymupdf

from app.config import PROJECT_ROOT
from app.services.ingestion.source_registry import SOURCES, SourceSpec

MANIFEST_PATH = PROJECT_ROOT / "data" / "manifests" / "source_manifest.json"
MAX_PDF_BYTES = 50 * 1024 * 1024
MIN_PDF_BYTES = 256

ALLOWED_OFFICIAL_HOSTS: frozenset[str] = frozenset(
    {
        "www.indiacode.nic.in",
        "indiacode.nic.in",
        "upload.indiacode.nic.in",
        "www.indiacode.gov.in",
        "indiacode.gov.in",
        "www.meity.gov.in",
        "meity.gov.in",
        "egazette.gov.in",
        "www.egazette.gov.in",
    }
)


def _build_ssl_context() -> ssl.SSLContext:
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        try:
            import certifi

            return ssl.create_default_context(cafile=certifi.where())
        except ImportError:
            return ssl.create_default_context()


def is_official_host(hostname: str | None) -> bool:
    if not hostname:
        return False
    host = hostname.lower().rstrip(".")
    return host in ALLOWED_OFFICIAL_HOSTS or host.endswith(".gov.in") or host.endswith(".nic.in")


class _OfficialRedirectHandler(HTTPRedirectHandler):
    """Reject redirects to non-official hosts on every redirect hop."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urlparse(newurl)
        if parsed.scheme not in {"http", "https"} or not is_official_host(parsed.hostname):
            raise ValueError(
                f"Blocked redirect to untrusted host '{parsed.hostname or 'unknown'}' ({newurl})"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_pdf(path: Path) -> tuple[int, str]:
    if not path.is_file():
        raise ValueError("PDF file is missing")
    size = path.stat().st_size
    if size < MIN_PDF_BYTES or size > MAX_PDF_BYTES:
        raise ValueError(f"File size ({size} bytes) is outside accepted PDF range ({MIN_PDF_BYTES}..{MAX_PDF_BYTES})")
    with path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise ValueError("File does not have a valid %PDF- header")
    try:
        with pymupdf.open(path) as document:
            if document.is_encrypted or len(document) == 0:
                raise ValueError("PDF is encrypted or contains no pages")
            page_count = len(document)
    except (pymupdf.FileDataError, RuntimeError) as exc:
        raise ValueError(f"PDF structure could not be opened: {exc}") from exc

    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return page_count, digest.hexdigest()


def _build_certifi_ssl_context() -> ssl.SSLContext | None:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return None


def _is_ssl_verify_error(exc: BaseException) -> bool:
    reason = getattr(exc, "reason", exc)
    return isinstance(reason, ssl.SSLError) or "CERTIFICATE_VERIFY_FAILED" in str(exc)


def _download_once(url: str, target: Path, *, ssl_context: ssl.SSLContext | None = None) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not is_official_host(parsed.hostname):
        raise ValueError(f"Refusing download from non-official host: {parsed.hostname}")

    ctx = ssl_context or _build_ssl_context()
    opener = build_opener(_OfficialRedirectHandler, HTTPSHandler(context=ctx))
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; NIYAM-source-ingestion/1.0)",
            "Accept": "application/pdf,application/octet-stream;q=0.9,*/*;q=0.5",
        },
    )
    with opener.open(request, timeout=30) as response:
        final_host = urlparse(response.geturl()).hostname
        if not is_official_host(final_host):
            raise ValueError(f"Source redirected away from an official government host: {final_host}")
        content_type = (response.headers.get_content_type() or "").lower()
        if content_type in {"text/html", "application/xhtml+xml"}:
            raise ValueError(f"Official source returned {content_type} instead of a PDF")
        if content_type and content_type not in {"application/pdf", "application/octet-stream", "binary/octet-stream"}:
            raise ValueError(f"Official source returned unexpected content-type '{content_type}'")

        total = 0
        with target.open("wb") as handle:
            while block := response.read(64 * 1024):
                total += len(block)
                if total > MAX_PDF_BYTES:
                    raise ValueError("PDF exceeds the configured 50 MB limit")
                handle.write(block)


def read_manifest() -> dict[str, dict[str, object]]:
    if not MANIFEST_PATH.exists():
        return {}
    try:
        value = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        documents = value.get("documents", {})
        return documents if isinstance(documents, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _write_record(manifest: dict[str, dict[str, object]], document_id: str, record: dict[str, object]) -> None:
    manifest[document_id] = record
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = MANIFEST_PATH.with_suffix(".json.tmp")
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "documents": manifest,
    }
    temporary.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    temporary.replace(MANIFEST_PATH)


def update_manifest_stages(document_id: str, **updates: object) -> dict[str, object]:
    """Update pipeline stage statuses in the manifest without clobbering download metadata."""
    manifest = read_manifest()
    record = dict(manifest.get(document_id, {"document_id": document_id}))
    record.update(updates)
    _write_record(manifest, document_id, record)
    return record


def download_source(source: SourceSpec, retries: int = 2) -> dict[str, object]:
    destination = source.file_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    previous_manifest = read_manifest()
    record = dict(previous_manifest.get(source.document_id, {}))
    errors: list[str] = []

    for attempt in range(retries + 1):
        temporary_path: Path | None = None
        try:
            descriptor, temp_name = tempfile.mkstemp(
                prefix=f".{source.document_id}.",
                suffix=".part",
                dir=destination.parent,
            )
            os.close(descriptor)
            temporary_path = Path(temp_name)
            try:
                _download_once(source.direct_file_url, temporary_path)
            except (OSError, URLError) as ssl_exc:
                if not _is_ssl_verify_error(ssl_exc):
                    raise
                certifi_ctx = _build_certifi_ssl_context()
                if certifi_ctx is None:
                    raise
                _download_once(source.direct_file_url, temporary_path, ssl_context=certifi_ctx)
            pages, checksum = validate_pdf(temporary_path)
            # Atomic replacement only after replacement is downloaded and validated.
            temporary_path.replace(destination)
            temporary_path = None
            record.update(
                {
                    "document_id": source.document_id,
                    "landing_page_url": source.landing_page_url,
                    "direct_file_url": source.direct_file_url,
                    "filename": destination.name,
                    "retrieved_at": datetime.now(timezone.utc).isoformat(),
                    "sha256": checksum,
                    "file_size_bytes": destination.stat().st_size,
                    "page_count": pages,
                    "registered": True,
                    "download_status": "downloaded",
                    "validation_status": "valid_pdf",
                    "extraction_status": record.get("extraction_status", "pending"),
                    "parsing_status": record.get("parsing_status", "pending"),
                    "chunking_status": record.get("chunking_status", "pending"),
                    "persistence_status": record.get("persistence_status", "pending"),
                    "warnings": [],
                }
            )
            _write_record(previous_manifest, source.document_id, record)
            return record
        except (OSError, URLError, ValueError, RuntimeError) as exc:
            errors.append(str(exc))
            if attempt < retries:
                time.sleep(0.5 * (2**attempt))
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)

    existing_invalid = destination.exists()
    record.update(
        {
            "document_id": source.document_id,
            "landing_page_url": source.landing_page_url,
            "direct_file_url": source.direct_file_url,
            "filename": source.expected_filename,
            "registered": True,
            "download_status": "failed" if existing_invalid else "pending",
            "validation_status": "invalid_pdf" if existing_invalid else "not_validated",
            "extraction_status": record.get("extraction_status", "pending"),
            "parsing_status": record.get("parsing_status", "pending"),
            "chunking_status": record.get("chunking_status", "pending"),
            "persistence_status": record.get("persistence_status", "pending"),
            "warnings": errors,
            "manual_placement": (
                f"Place the official PDF at data/raw/{source.expected_filename}, "
                "then run scripts/verify_sources.py"
            ),
        }
    )
    _write_record(previous_manifest, source.document_id, record)
    return record


def verify_source(source: SourceSpec) -> dict[str, object]:
    """Validate an existing source PDF on disk and sync its manifest entry without downloading."""
    existing = read_manifest()
    item = dict(existing.get(source.document_id, {}))
    base = {
        "document_id": source.document_id,
        "landing_page_url": source.landing_page_url,
        "direct_file_url": source.direct_file_url,
        "filename": source.expected_filename,
        "registered": True,
        "extraction_status": item.get("extraction_status", "pending"),
        "parsing_status": item.get("parsing_status", "pending"),
        "chunking_status": item.get("chunking_status", "pending"),
        "persistence_status": item.get("persistence_status", "pending"),
    }

    if not source.file_path.exists():
        item.update(
            base
            | {
                "download_status": "missing",
                "validation_status": "not_validated",
                "sha256": None,
                "file_size_bytes": None,
                "page_count": None,
                "warnings": [f"Source PDF missing at data/raw/{source.expected_filename}"],
                "manual_placement": (
                    f"Download from {source.landing_page_url} and save to data/raw/{source.expected_filename}"
                ),
            }
        )
        _write_record(existing, source.document_id, item)
        return item

    try:
        pages, checksum = validate_pdf(source.file_path)
        item.update(
            base
            | {
                "sha256": checksum,
                "file_size_bytes": source.file_path.stat().st_size,
                "page_count": pages,
                "download_status": "downloaded",
                "validation_status": "valid_pdf",
                "warnings": item.get("warnings", []) if item.get("validation_status") == "valid_pdf" else [],
            }
        )
    except (OSError, ValueError, RuntimeError) as exc:
        item.update(
            base
            | {
                "sha256": None,
                "file_size_bytes": source.file_path.stat().st_size if source.file_path.exists() else None,
                "page_count": None,
                "download_status": "invalid",
                "validation_status": "invalid_pdf",
                "warnings": [str(exc)],
            }
        )
    _write_record(existing, source.document_id, item)
    return item


def verify_all() -> list[dict[str, object]]:
    return [verify_source(source) for source in SOURCES]


def download_all(force: bool = False) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for source in SOURCES:
        if not force and source.file_path.exists():
            verified = verify_source(source)
            if verified.get("validation_status") == "valid_pdf":
                results.append(verified)
                continue
        results.append(download_source(source))
    return results
