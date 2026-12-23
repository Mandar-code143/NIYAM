from __future__ import annotations

from pathlib import Path

import fitz
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database.database import create_database_engine, get_db, init_database
from app.main import create_app
from tests.auth_helpers import authenticate_test_client


def _make_pdf_bytes(text_body: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text_body, fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_custom_pdf_html_upload_validation_sanitization_and_isolation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("CHROMA_PERSIST_DIR", str(tmp_path / "chroma"))
    db_file = tmp_path / "upload_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with sf() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_db] = override_db

    admin = TestClient(app)
    authenticate_test_client(admin, username="upload_admin", email="upadmin@niyam.in")

    # 1. Invalid extension rejected
    bad_ext = admin.post(
        "/api/documents/upload",
        files={"file": ("malware.exe", b"MZ" + b"x" * 100, "application/octet-stream")},
        data={"title": "Bad Exe"},
    )
    assert bad_ext.status_code == 422

    # 2. Invalid MIME / non-PDF header rejected
    bad_pdf = admin.post(
        "/api/documents/upload",
        files={"file": ("../../traversal.pdf", b"not actually a pdf file" * 10, "application/pdf")},
        data={"title": "Fake PDF"},
    )
    assert bad_pdf.status_code == 422

    # 3. Empty HTML rejected
    empty_html = admin.post(
        "/api/documents/upload",
        files={"file": ("empty.html", b"<html><body>   </body></html>", "text/html")},
        data={"title": "Empty HTML"},
    )
    assert empty_html.status_code == 422

    # 4. Valid HTML with dangerous scripts/event handlers stripped & sections indexed
    html_bytes = (
        "<html><head><script>alert('xss')</script></head><body>"
        "<h1>CERT-In Directions</h1>"
        "<p onclick=\"steal()\">Section 1: Cyber Incident Reporting.–All service providers must report "
        "cyber incidents within six hours to CERT-In under official directions.</p>"
        "<a href=\"javascript:alert(1)\">Link</a>"
        "</body></html>"
    ).encode("utf-8")
    up_html = admin.post(
        "/api/documents/upload",
        files={"file": ("directions.html", html_bytes, "text/html")},
        data={
            "title": "CERT-In Cyber Directions 2022",
            "document_type": "regulation",
            "year": "2022",
            "jurisdiction": "India",
            "issuing_authority": "CERT-In",
            "visibility": "private",
        },
    )
    assert up_html.status_code == 201, up_html.text
    html_doc = up_html.json()
    assert html_doc["id"].startswith("DOC_")
    assert html_doc["source_format"] == "html"
    assert html_doc["provision_count"] >= 1
    assert any("Sanitized untrusted HTML" in w for w in html_doc["warnings"])

    # Verify stored HTML on disk has zero <script> or onclick=
    stored_html_path = tmp_path / "uploads" / html_doc["id"] / "source.html"
    assert stored_html_path.exists()
    stored_text = stored_html_path.read_text(encoding="utf-8").lower()
    assert "<script" not in stored_text
    assert "onclick" not in stored_text
    assert "javascript:" not in stored_text

    # 5. Valid PDF upload & searchable via library + retrieval
    pdf_bytes = _make_pdf_bytes(
        "Section 12: Cross-Border Transfer Audit.–A Data Fiduciary must log approved cross-border transfers."
    )
    up_pdf = admin.post(
        "/api/documents/upload",
        files={"file": ("../../evil_path.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Custom Audit Guideline", "document_type": "guideline", "year": "2025"},
    )
    assert up_pdf.status_code == 201
    pdf_doc = up_pdf.json()
    assert pdf_doc["provision_count"] >= 1

    # Duplicate checksum rejected with 409
    dup_pdf = admin.post(
        "/api/documents/upload",
        files={"file": ("copy.pdf", pdf_bytes, "application/pdf")},
        data={"title": "Duplicate Guideline"},
    )
    assert dup_pdf.status_code == 409

    # Owner can search newly uploaded PDF in Library Search
    search_resp = admin.get("/api/library/search", params={"q": "cross-border transfers"})
    assert search_resp.status_code == 200
    assert any(item["document_id"] == pdf_doc["id"] for item in search_resp.json()["items"])

    # Unstructured PDF without numbered markers is marked needs_review cleanly
    unstructured_pdf = _make_pdf_bytes(
        "Advisory circular regarding general security awareness across government offices and contractors."
    )
    up_unstruct = admin.post(
        "/api/documents/upload",
        files={"file": ("circular.pdf", unstructured_pdf, "application/pdf")},
        data={"title": "General Circular", "document_type": "circular", "year": "2025"},
    )
    assert up_unstruct.status_code == 201
    assert up_unstruct.json()["ingestion_status"] == "needs_review"

    # Second associate cannot see first user's private uploaded documents
    admin.post(
        "/api/auth/users",
        json={
            "username": "other_assoc",
            "email": "other@niyam.in",
            "full_name": "Other Associate",
            "password": "OtherUserPass123",
            "role": "associate",
        },
    )
    other = TestClient(app)
    l2 = other.post("/api/auth/login", json={"identifier": "other_assoc", "password": "OtherUserPass123"})
    other.headers.update({"X-CSRF-Token": l2.json()["csrf_token"]})
    other_docs = [d["id"] for d in other.get("/api/documents").json()]
    assert pdf_doc["id"] not in other_docs
    assert other.get(f"/api/documents/{pdf_doc['id']}/sections").status_code == 403

    # URL import rejects non-HTTPS, untrusted hosts, and SSRF loopback hosts
    bad_scheme = admin.post(
        "/api/documents/import-url",
        json={"url": "http://www.meity.gov.in/test.pdf", "title": "Insecure"},
    )
    assert bad_scheme.status_code == 422

    bad_host = admin.post(
        "/api/documents/import-url",
        json={"url": "https://evil-mirror.example.com/act.pdf", "title": "Untrusted"},
    )
    assert bad_host.status_code == 422

    ssrf_host = admin.post(
        "/api/documents/import-url",
        json={"url": "https://127.0.0.1/secret.pdf", "title": "SSRF"},
    )
    assert ssrf_host.status_code == 422

    engine.dispose()
