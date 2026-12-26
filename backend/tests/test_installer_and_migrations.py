from __future__ import annotations

from pathlib import Path
import shutil
import sqlite3

import fitz
from sqlalchemy import text

from app.config import PROJECT_ROOT, Settings
from app.database.database import create_database_engine
from app.database.migrations import MIGRATIONS, get_migration_status, upgrade_database
from scripts.bootstrap_install import run_bootstrap


def _write_valid_pdf(target: Path, text_body: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text_body)
    doc.save(target)
    doc.close()


def _create_temp_project(tmp_path: Path, *, with_env: bool = False, corrupt_spdi: bool = False, missing_dpdp: bool = False) -> Path:
    root = tmp_path / "niyam_inst"
    (root / "backend").mkdir(parents=True, exist_ok=True)
    (root / "data" / "raw").mkdir(parents=True, exist_ok=True)
    (root / "data" / "manifests").mkdir(parents=True, exist_ok=True)

    (root / ".env.example").write_text(
        "GEMINI_API_KEY=\n"
        "GEMINI_MODEL=gemini-2.5-flash\n"
        "DATABASE_URL=sqlite:///./storage/niyam.db\n"
        "CORS_ORIGINS=http://localhost:3000\n"
        "EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2\n"
        "CHROMA_PERSIST_DIR=storage/chroma\n"
        "RRF_K=60\n",
        encoding="utf-8",
    )
    if with_env:
        (root / ".env").write_text(
            "GEMINI_API_KEY=keep-existing-key\n"
            "GEMINI_MODEL=gemini-2.5-flash\n"
            "DATABASE_URL=sqlite:///./storage/niyam.db\n"
            "CORS_ORIGINS=http://localhost:3000\n"
            "EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2\n"
            "CHROMA_PERSIST_DIR=storage/chroma\n"
            "RRF_K=60\n",
            encoding="utf-8",
        )

    samples = {
        "IT_ACT_2000.pdf": "CHAPTER IX - PENALTIES\n43A. Compensation for failure to protect data.\nWhere a body corporate handles sensitive personal data...",
        "DPDP_ACT_2023.pdf": "CHAPTER II - OBLIGATIONS\n8. General obligations of Data Fiduciary.\nA Data Fiduciary shall protect personal data...",
        "SPDI_RULES_2011.pdf": "8. Reasonable Security Practices and Procedures.\nA body corporate shall comply with ISO 27001.",
        "DPDP_RULES_2025.pdf": "6. Reasonable security safeguards.\nA Data Fiduciary shall protect personal data by encryption.",
        "IT_INTERMEDIARY_RULES_2021.pdf": "PART I\n3. (1) Due diligence by an intermediary: An intermediary shall observe due diligence.",
        "IT_INTERMEDIARY_AMENDMENT_2026.pdf": "MINISTRY OF ELECTRONICS AND INFORMATION TECHNOLOGY\nG.S.R. 120(E) synthetically generated information amendment.",
        "IT_INTERMEDIARY_CORRIGENDUM_2026.pdf": "MINISTRY OF ELECTRONICS AND INFORMATION TECHNOLOGY\nCORRIGENDA\nG.S.R. 148(E) dated 26th February, 2026.",
        "DPDP_COMMENCEMENT_2025.pdf": "MINISTRY OF ELECTRONICS AND INFORMATION TECHNOLOGY\nG.S.R. 843(E) phased commencement notification.",
    }
    for fname, content in samples.items():
        if missing_dpdp and fname == "DPDP_ACT_2023.pdf":
            continue
        path = root / "data" / "raw" / fname
        if corrupt_spdi and fname == "SPDI_RULES_2011.pdf":
            path.write_text("NOT A PDF", encoding="utf-8")
        else:
            _write_valid_pdf(path, content)
    return root


def test_day3_database_copy_upgrade_preserves_records_and_is_idempotent(tmp_path: Path) -> None:
    db_copy = tmp_path / "day3_copy.db"
    src_db = PROJECT_ROOT / "storage" / "niyam.db"
    if src_db.exists():
        shutil.copy2(src_db, db_copy)
        # Simulate pre-Day-4 DB without schema_migrations / evaluation_runs
        with sqlite3.connect(db_copy) as conn:
            conn.execute("DROP TABLE IF EXISTS schema_migrations")
            conn.execute("DROP TABLE IF EXISTS evaluation_runs")
            pre_docs = conn.execute("SELECT count(*) FROM documents").fetchone()[0]
            pre_sections = conn.execute("SELECT count(*) FROM sections").fetchone()[0]
            pre_threads = conn.execute("SELECT count(*) FROM threads").fetchone()[0]
            pre_answers = conn.execute("SELECT count(*) FROM answers").fetchone()[0]
    else:
        pre_docs = pre_sections = pre_threads = pre_answers = 0

    engine = create_database_engine(f"sqlite:///{db_copy.as_posix()}")
    applied_first = upgrade_database(engine)
    assert len(applied_first) == len(MIGRATIONS)
    status = get_migration_status(engine)
    assert status["up_to_date"] is True
    assert status["current_revision"] == MIGRATIONS[-1].revision

    # Re-running upgrade is a safe no-op
    applied_second = upgrade_database(engine)
    assert applied_second == []

    if src_db.exists():
        with engine.connect() as conn:
            assert conn.execute(text("SELECT count(*) FROM documents")).scalar() == pre_docs
            assert conn.execute(text("SELECT count(*) FROM sections")).scalar() == pre_sections
            assert conn.execute(text("SELECT count(*) FROM threads")).scalar() == pre_threads
            assert conn.execute(text("SELECT count(*) FROM answers")).scalar() == pre_answers


def test_bootstrap_fresh_preserve_env_and_rerun_idempotency(tmp_path: Path) -> None:
    root = _create_temp_project(tmp_path, with_env=False)
    report1 = run_bootstrap(root, allow_download=False, skip_vector_index=True)

    # Without GEMINI_API_KEY and with skipped vector index, reports degraded cleanly (not failed, not full success)
    assert report1.status == "degraded"
    assert report1.env_status == "created_from_example"
    assert report1.gemini_configured is False
    assert report1.sources_verified == 8
    assert report1.document_count == 8
    assert report1.migration_revision == MIGRATIONS[-1].revision
    assert any("GEMINI_API_KEY is unset" in w for w in report1.warnings)

    # Now user places custom key in .env and re-runs installer -> .env MUST be preserved!
    env_file = root / ".env"
    env_file.write_text(
        env_file.read_text(encoding="utf-8").replace("GEMINI_API_KEY=", "GEMINI_API_KEY=my-secret-value"),
        encoding="utf-8",
    )
    report2 = run_bootstrap(root, allow_download=False, skip_vector_index=True)
    assert report2.env_status == "preserved"
    assert report2.gemini_configured is True
    assert "my-secret-value" in env_file.read_text(encoding="utf-8")
    assert report2.newly_applied_migrations == []
    assert report2.document_count == 8


def test_bootstrap_reports_missing_corrupt_pdfs_and_chroma_degraded_honestly(tmp_path: Path, monkeypatch) -> None:
    missing_root = _create_temp_project(tmp_path / "missing", missing_dpdp=True)
    r_missing = run_bootstrap(missing_root, allow_download=False, skip_vector_index=True)
    # Non-fatal partial bootstrap: ingests the 7 valid PDFs instead of leaving 0 provisions,
    # while honestly reporting status="degraded" and listing the missing source.
    assert r_missing.status == "degraded"
    assert r_missing.sources_verified == 7
    assert r_missing.document_count == 7
    assert "DPDP_ACT_2023" in r_missing.missing_or_invalid_sources

    corrupt_root = _create_temp_project(tmp_path / "corrupt", corrupt_spdi=True)
    r_corrupt = run_bootstrap(corrupt_root, allow_download=False, skip_vector_index=True)
    assert r_corrupt.status == "degraded"
    assert r_corrupt.sources_verified == 7
    assert r_corrupt.document_count == 7
    assert "SPDI_RULES_2011" in r_corrupt.missing_or_invalid_sources

    # When zero valid PDFs exist, bootstrap fails immediately.
    empty_root = tmp_path / "no_pdfs"
    (empty_root / "data" / "raw").mkdir(parents=True)
    (empty_root / ".env.example").write_text("GEMINI_API_KEY=\n", encoding="utf-8")
    r_empty = run_bootstrap(empty_root, allow_download=False, skip_vector_index=True)
    assert r_empty.status == "failed"
    assert r_empty.sources_verified == 0

    # Simulate unavailable embedding/ChromaDB during Stage H -> degraded status, never fake completed
    ok_root = _create_temp_project(tmp_path / "vecfail", with_env=True)
    from app.services.retrieval import vector_index_manager

    def _boom_sync(*args, **kwargs):
        return vector_index_manager.VectorIndexSyncReport(
            status="failed",
            collection_name="niyam_legal_chunks_v1",
            embedding_model="sentence-transformers/all-MiniLM-L6-v2",
            embedding_dimension=None,
            expected_chunks=4,
            indexed_chunks=0,
            upserted_chunks=0,
            deleted_stale_chunks=0,
            rebuilt=False,
            corpus_hash="",
            elapsed_ms=1.0,
            error="Simulated offline embedding model failure",
        )

    monkeypatch.setattr(vector_index_manager, "sync_vector_index", _boom_sync)
    r_vec = run_bootstrap(ok_root, allow_download=False, skip_vector_index=False)
    assert r_vec.status == "degraded"
    assert r_vec.vector_index_status == "failed"
    assert any("Vector index unavailable" in w for w in r_vec.warnings)
