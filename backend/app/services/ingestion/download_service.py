from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

import fitz

from app.config import PROJECT_ROOT
from app.services.ingestion.source_registry import SOURCES, SourceSpec

MANIFEST_PATH = PROJECT_ROOT / "data" / "manifests" / "source_manifest.json"
MAX_PDF_BYTES = 50 * 1024 * 1024


def validate_pdf(path: Path) -> tuple[int, str]:
    if not path.is_file() or path.stat().st_size < 1_024 or path.stat().st_size > MAX_PDF_BYTES:
        raise ValueError("File is missing or outside the accepted PDF size range")
    with path.open("rb") as handle:
        if handle.read(5) != b"%PDF-":
            raise ValueError("Downloaded file does not have a PDF header")
    try:
        with fitz.open(path) as document:
            if document.is_encrypted or len(document) == 0:
                raise ValueError("PDF is encrypted or contains no pages")
            return len(document), hashlib.sha256(path.read_bytes()).hexdigest()
    except (fitz.FileDataError, RuntimeError) as exc:
        raise ValueError(f"PDF structure could not be opened: {exc}") from exc


def _download_once(url: str, target: Path) -> None:
    request = Request(url, headers={"User-Agent": "NIYAM-source-ingestion/1.0", "Accept": "application/pdf"})
    with urlopen(request, timeout=30) as response:
        final_host = response.geturl().split("/")[2].lower()
        original_host = url.split("/")[2].lower()
        if final_host != original_host and not final_host.endswith(".gov.in"):
            raise ValueError("Source redirected away from an official government host")
        content_type = response.headers.get_content_type()
        if content_type not in {"application/pdf", "application/octet-stream"}:
            raise ValueError(f"Official source returned {content_type}, not a PDF")
        total = 0
        with target.open("wb") as handle:
            while block := response.read(64 * 1024):
                total += len(block)
                if total > MAX_PDF_BYTES:
                    raise ValueError("PDF exceeds the configured 50 MB limit")
                handle.write(block)


def download_source(source: SourceSpec, retries: int = 2) -> dict[str, object]:
    destination = source.file_path
    destination.parent.mkdir(parents=True, exist_ok=True)
    previous_manifest = read_manifest()
    record = dict(previous_manifest.get(source.document_id, {}))
    errors: list[str] = []
    for attempt in range(retries + 1):
        temporary_path: Path | None = None
        try:
            descriptor, temp_name = tempfile.mkstemp(prefix=f".{source.document_id}.", suffix=".part", dir=destination.parent)
            os.close(descriptor)
            temporary_path = Path(temp_name)
            _download_once(source.direct_file_url, temporary_path)
            pages, checksum = validate_pdf(temporary_path)
            temporary_path.replace(destination)
            record.update({
                "document_id": source.document_id,
                "landing_page_url": source.landing_page_url,
                "direct_file_url": source.direct_file_url,
                "filename": destination.name,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "sha256": checksum,
                "file_size_bytes": destination.stat().st_size,
                "page_count": pages,
                "download_status": "downloaded",
                "validation_status": "valid_pdf",
                "extraction_status": "pending",
                "warnings": [],
            })
            _write_record(previous_manifest, source.document_id, record)
            return record
        except (OSError, URLError, ValueError, RuntimeError) as exc:
            errors.append(str(exc))
            if attempt < retries:
                time.sleep(0.5 * (2**attempt))
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
    record.update({
        "document_id": source.document_id,
        "landing_page_url": source.landing_page_url,
        "direct_file_url": source.direct_file_url,
        "filename": source.expected_filename,
        "download_status": "pending",
        "validation_status": "not_validated",
        "warnings": errors,
        "manual_placement": f"Place the official PDF at data/raw/{source.expected_filename}, then run scripts/verify_sources.py",
    })
    _write_record(previous_manifest, source.document_id, record)
    return record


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
    temporary.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(), "documents": manifest}, indent=2), encoding="utf-8")
    temporary.replace(MANIFEST_PATH)


def download_all() -> list[dict[str, object]]:
    existing = read_manifest()
    results: list[dict[str, object]] = []
    for source in SOURCES:
        if source.file_path.exists():
            try:
                pages, checksum = validate_pdf(source.file_path)
                item = dict(existing.get(source.document_id, {}))
                item.update({"document_id": source.document_id, "landing_page_url": source.landing_page_url,
                             "direct_file_url": source.direct_file_url, "filename": source.file_path.name,
                             "sha256": checksum, "file_size_bytes": source.file_path.stat().st_size,
                             "page_count": pages, "download_status": "downloaded", "validation_status": "valid_pdf",
                             "extraction_status": item.get("extraction_status", "pending"), "warnings": item.get("warnings", [])})
                _write_record(existing, source.document_id, item)
                results.append(item)
                continue
            except (OSError, ValueError, RuntimeError) as exc:
                source.file_path.unlink(missing_ok=True)
                print(f"{source.document_id}: existing file failed validation and was removed: {exc}")
        results.append(download_source(source))
        existing = read_manifest()
    return results
