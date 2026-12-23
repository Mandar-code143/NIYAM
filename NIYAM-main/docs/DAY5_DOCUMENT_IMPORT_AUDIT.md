# NIYAM — Day 5 Custom Document Import Audit

**Audit Timestamp:** 2026-12-22T20:14:00+05:30  
**Scope:** Arbitrary PDF Upload, HTML Sanitized Upload, Official Government HTTPS URL Import

---

## 1. Security & Validation Controls Verified

- **API Endpoints:**
  - `POST /api/documents/upload` (multipart file + metadata, 25 MB `MAX_UPLOAD_BYTES` enforcement)
  - `POST /api/documents/import-url` (HTTPS official `.gov.in` / `.nic.in` import)
  - `GET /api/documents/{document_id}/status` & `POST /api/documents/{document_id}/retry`
- **File & Content Validation (`backend/app/services/ingestion/custom_ingestion_service.py`):**
  - Rejects disallowed extensions (`.exe`, etc.) and mismatched MIME types with HTTP `422`.
  - Validates `%PDF-` signature bytes and opens via PyMuPDF to reject encrypted or 0-page/corrupt PDFs.
  - Rejects traversal filenames cleanly by generating immutable UUID document IDs (`DOC_<HEX>`) stored strictly under controlled `data/uploads/<DOC_ID>/source.<ext>` paths.
  - Computes SHA-256 checksums and rejects duplicate uploads per accessible scope with HTTP `409`.
- **HTML Sanitization (`backend/app/services/ingestion/html_extractor.py`):**
  - Parses uploaded HTML with BeautifulSoup (`lxml`), strips `<script>`, `<style>`, `<iframe>`, `<object>`, `<embed>`, `<svg>`, `<form>` tags, all `on*` inline event attributes, and `javascript:`/`vbscript:`/`data:` URIs **before** persisting sanitized bytes to disk.
  - Appends explicit `"Sanitized untrusted HTML: stripped ..."` warning to `Document.warnings_json`.
- **SSRF & Redirect Protection (`_assert_safe_official_https_url`):**
  - Requires `https://` and verified `.gov.in` / `.nic.in` allow-listed hostnames.
  - Resolves DNS via `socket.getaddrinfo` and rejects loopback (`127.0.0.1`, `::1`), private (`10.x`, `192.168.x`, `172.16-31.x`), link-local (`169.254.169.254`), multicast, or reserved IPs before opening connections and on every HTTP redirect hop.

---

## 2. Automated Verification (`backend/tests/test_custom_ingestion.py`)

Verified in `test_custom_pdf_html_upload_validation_sanitization_and_isolation`:

1. `.exe` upload, spoofed PDF magic bytes, and empty HTML rejected (`422`).
2. Malicious HTML containing `<script>alert('xss')</script>`, `onclick="steal()"`, and `href="javascript:alert(1)"` sanitized on disk (zero `<script`, `onclick`, or `javascript:` present), parsed into sections, indexed into FTS5 + ChromaDB, and labeled with sanitization warnings.
3. Valid PDF upload with traversal filename (`../../evil_path.pdf`) stored safely under `DOC_*`, searchable via `GET /api/library/search`, and isolated (`visibility="private"`) so another associate cannot list, read, or retrieve its sections (`403`/`404`/empty hits).
4. Unstructured PDF lacking statutory numbering persisted honestly with `ingestion_status="needs_review"` rather than fake section IDs.
5. `http://localhost`, private IP URLs, and third-party non-government HTTPS domains blocked cleanly (`422`).
