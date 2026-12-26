from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
import json
from pathlib import Path
import sys
from typing import Any

from dotenv import dotenv_values
from sqlalchemy import func, select

DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass
class BootstrapReport:
    status: str  # "completed" | "degraded" | "failed"
    project_root: str
    env_status: str
    env_warnings: list[str] = field(default_factory=list)
    gemini_configured: bool = False
    sources_verified: int = 0
    sources_total: int = 0
    missing_or_invalid_sources: list[str] = field(default_factory=list)
    migration_revision: str | None = None
    newly_applied_migrations: list[str] = field(default_factory=list)
    document_count: int = 0
    section_count: int = 0
    chunk_count: int = 0
    fts5_in_sync: bool = False
    embedding_model_status: str = "pending"
    vector_index_status: str = "pending"
    indexed_chunk_count: int = 0
    evaluation_dataset_status: str = "pending"
    evaluation_dataset_cases: int = 0
    evaluation_dataset_sha256: str | None = None
    corpus_hash: str = ""
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _validate_env(project_root: Path, check_only: bool) -> tuple[str, bool, list[str], dict[str, str | None]]:
    example_path = project_root / ".env.example"
    env_path = project_root / ".env"
    warnings: list[str] = []

    if env_path.exists():
        env_status = "preserved"
    elif example_path.exists():
        if check_only:
            env_status = "missing_would_create"
        else:
            env_path.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")
            env_status = "created_from_example"
    else:
        env_status = "missing_example"
        warnings.append(".env.example not found; environment variables rely on process defaults.")

    values = dotenv_values(env_path) if env_path.exists() else (dotenv_values(example_path) if example_path.exists() else {})
    gemini_key = (values.get("GEMINI_API_KEY") or "").strip()
    gemini_configured = bool(gemini_key)
    if not gemini_configured:
        warnings.append(
            "GEMINI_API_KEY is unset in .env. Corpus ingestion, library, threads, and retrieval work offline; "
            "set GEMINI_API_KEY in .env to enable AI answer generation."
        )

    required_keys = [
        "GEMINI_MODEL",
        "DATABASE_URL",
        "CORS_ORIGINS",
        "EMBEDDING_MODEL",
        "CHROMA_PERSIST_DIR",
        "RRF_K",
    ]
    missing_keys = [k for k in required_keys if not (values.get(k) or "").strip()]
    if missing_keys:
        warnings.append(
            f"Using default backend config for unset .env keys: {', '.join(missing_keys)}"
        )

    return env_status, gemini_configured, warnings, dict(values)


def run_bootstrap(
    project_root: Path = DEFAULT_PROJECT_ROOT,
    *,
    allow_download: bool = True,
    skip_vector_index: bool = False,
    skip_eval_dataset: bool = False,
    check_only: bool = False,
    settings_override=None,
) -> BootstrapReport:
    backend_dir = project_root / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.config import Settings, get_settings, resolve_database_url
    from app.database.database import create_database_engine
    from app.database.migrations import get_migration_status, upgrade_database
    from app.database.models import Chunk, Document, Section
    from app.services.ingestion import download_service
    from app.services.ingestion.download_service import download_source, validate_pdf, verify_source
    from app.services.ingestion.ingestion_service import ingest_all, ingest_document
    from app.services.ingestion.source_registry import SOURCES, SourceSpec
    from app.services.retrieval.fts_index_manager import get_fts_status, sync_fts_indexes
    from app.services.retrieval import vector_index_manager
    from sqlalchemy.orm import sessionmaker

    root = project_root.resolve()
    is_isolated_root = root != DEFAULT_PROJECT_ROOT.resolve()
    env_status, gemini_configured, env_warnings, env_map = _validate_env(root, check_only=check_only)

    if settings_override is not None:
        cfg = settings_override
    elif is_isolated_root:
        raw_db = (env_map.get("DATABASE_URL") or "").strip()
        if raw_db.startswith("sqlite:///./"):
            db_url = f"sqlite:///{(root / raw_db.removeprefix('sqlite:///./')).resolve().as_posix()}"
        elif raw_db:
            db_url = raw_db
        else:
            db_url = f"sqlite:///{(root / 'storage' / 'niyam.db').resolve().as_posix()}"
        raw_chroma = (env_map.get("CHROMA_PERSIST_DIR") or "storage/chroma").strip()
        chroma_dir = (root / raw_chroma).resolve() if not Path(raw_chroma).is_absolute() else Path(raw_chroma)
        base_cfg = get_settings()
        cfg = Settings(
            database_url=db_url,
            gemini_api_key=(env_map.get("GEMINI_API_KEY") or "").strip() or None,
            gemini_model=(env_map.get("GEMINI_MODEL") or base_cfg.gemini_model).strip(),
            cors_origins=base_cfg.cors_origins,
            embedding_model=(env_map.get("EMBEDDING_MODEL") or base_cfg.embedding_model).strip(),
            embedding_device=(env_map.get("EMBEDDING_DEVICE") or base_cfg.embedding_device).strip(),
            chroma_persist_dir=chroma_dir,
            chroma_collection_name=(env_map.get("CHROMA_COLLECTION_NAME") or base_cfg.chroma_collection_name).strip(),
        )
    else:
        cfg = get_settings()

    report = BootstrapReport(
        status="completed",
        project_root=str(root),
        env_status=env_status,
        env_warnings=list(env_warnings),
        gemini_configured=gemini_configured,
        sources_total=len(SOURCES),
        warnings=list(env_warnings),
    )

    class _ScopedSourceSpec(SourceSpec):
        @property
        def file_path(self) -> Path:  # type: ignore[override]
            return root / "data" / "raw" / self.expected_filename

    def _scope_spec(src: SourceSpec) -> SourceSpec:
        if not is_isolated_root:
            return src
        return _ScopedSourceSpec(
            document_id=src.document_id,
            title=src.title,
            short_title=src.short_title,
            document_type=src.document_type,
            jurisdiction=src.jurisdiction,
            year=src.year,
            issuing_authority=src.issuing_authority,
            landing_page_url=src.landing_page_url,
            direct_file_url=src.direct_file_url,
            expected_filename=src.expected_filename,
            source_version=src.source_version,
            publication_date=src.publication_date,
        )

    orig_manifest_path = download_service.MANIFEST_PATH
    if is_isolated_root:
        download_service.MANIFEST_PATH = root / "data" / "manifests" / "source_manifest.json"

    try:
        # Stage E: Official PDF source verification
        raw_dir = root / "data" / "raw"
        scoped_specs = [_scope_spec(s) for s in SOURCES]
        valid_specs: list[SourceSpec] = []
        for spec in scoped_specs:
            local_pdf = raw_dir / spec.expected_filename
            if check_only:
                try:
                    validate_pdf(local_pdf)
                    valid = True
                except ValueError:
                    valid = False
            else:
                rec = verify_source(spec)
                if rec.get("validation_status") != "valid_pdf" and allow_download:
                    rec = download_source(spec)
                valid = rec.get("validation_status") == "valid_pdf"

            if valid:
                report.sources_verified += 1
                valid_specs.append(spec)
            else:
                report.missing_or_invalid_sources.append(spec.document_id)
                msg = (
                    f"Source {spec.document_id} missing or invalid at data/raw/{spec.expected_filename}. "
                    "Place the official government PDF there and re-run installer."
                )
                report.warnings.append(msg)

        if report.missing_or_invalid_sources:
            if report.sources_verified == 0:
                report.status = "failed"
                report.errors.extend(
                    w for w in report.warnings if "missing or invalid at data/raw/" in w
                )
                return report
            # Non-fatal partial bootstrap: continue ingesting all verified PDFs instead of
            # leaving the database with 0 provisions; status stays honestly "degraded".
            if report.status == "completed":
                report.status = "degraded"

        if check_only:
            db_url = resolve_database_url(cfg.database_url)
            if db_url.startswith("sqlite:///"):
                db_file = Path(db_url.removeprefix("sqlite:///"))
                if db_file.exists():
                    readonly_engine = create_database_engine(db_url)
                    try:
                        mig_status = get_migration_status(readonly_engine)
                        report.migration_revision = (
                            str(mig_status.get("current_revision"))
                            if mig_status.get("current_revision")
                            else None
                        )
                        ro_sf = sessionmaker(
                            bind=readonly_engine, autoflush=False, expire_on_commit=False
                        )
                        with ro_sf() as ro_session:
                            report.document_count = int(
                                ro_session.scalar(select(func.count(Document.id))) or 0
                            )
                            report.section_count = int(
                                ro_session.scalar(select(func.count(Section.id))) or 0
                            )
                            report.chunk_count = int(
                                ro_session.scalar(select(func.count(Chunk.id))) or 0
                            )
                            report.fts5_in_sync = bool(get_fts_status(ro_session).in_sync)
                            ret_status = vector_index_manager.get_retrieval_system_status(
                                ro_session, settings=cfg
                            )
                            report.indexed_chunk_count = ret_status.indexed_chunk_count
                            report.vector_index_status = (
                                "synced"
                                if ret_status.index_in_sync
                                else ("degraded" if ret_status.degraded_mode else "out_of_sync")
                            )
                    except Exception:
                        pass
                    finally:
                        readonly_engine.dispose()
            return report

        # Stage F: Database initialization & versioned schema migration
        target_engine = create_database_engine(resolve_database_url(cfg.database_url))
        try:
            report.newly_applied_migrations = upgrade_database(target_engine)
            mig_status = get_migration_status(target_engine)
            report.migration_revision = str(mig_status.get("current_revision") or "")
        except Exception as exc:
            report.status = "failed"
            report.errors.append(f"Database migration failed: {exc}")
            return report

        session_factory = sessionmaker(bind=target_engine, autoflush=False, expire_on_commit=False)

        # Stage G: Idempotent corpus bootstrap
        with session_factory() as session:
            existing_docs = {d.id: d for d in session.scalars(select(Document)).all()}
            needs_ingest = [
                spec.document_id
                for spec in valid_specs
                if spec.document_id not in existing_docs
                or existing_docs[spec.document_id].ingestion_status not in {"completed", "needs_review"}
            ]
            if needs_ingest:
                if is_isolated_root:
                    for spec in valid_specs:
                        summary = ingest_document(
                            session=session,
                            source=spec,
                            force=False,
                            track_live=False,
                        )
                        if summary.persistence_status == "failed":
                            report.errors.append(
                                f"Corpus ingestion failed for {spec.document_id}: {summary.warnings}"
                            )
                            report.status = "failed"
                else:
                    summaries = ingest_all(session=session, document_ids=needs_ingest, force=False)
                    for summary in summaries:
                        if summary.persistence_status == "failed":
                            report.errors.append(
                                f"Corpus ingestion failed for {summary.document_id}: {summary.warnings}"
                            )
                            report.status = "failed"

            report.document_count = int(session.scalar(select(func.count(Document.id))) or 0)
            report.section_count = int(session.scalar(select(func.count(Section.id))) or 0)
            report.chunk_count = int(session.scalar(select(func.count(Chunk.id))) or 0)

            if report.status == "failed":
                return report

            # Populate verified DPDP Act phased commencement LegalStatus rows from G.S.R. 843(E)
            from app.services.ingestion.dpdp_legal_status import sync_dpdp_legal_status

            sync_dpdp_legal_status(session)

            # Stage H: Retrieval index synchronization (FTS5 + ChromaDB)
            sync_fts_indexes(session)
            fts_status = get_fts_status(session)
            report.fts5_in_sync = bool(fts_status.in_sync)
            if not fts_status.fts5_available:
                report.warnings.append("SQLite FTS5 unavailable; runtime will use Python lexical fallback.")
            elif not fts_status.in_sync:
                report.warnings.append(f"FTS5 sync incomplete: {fts_status.reason}")

            if skip_vector_index:
                report.vector_index_status = "skipped"
                report.status = "degraded"
                report.warnings.append(
                    "Vector indexing skipped (--skip-vector-index). Semantic search is degraded until /api/retrieval/reindex runs."
                )
            else:
                vec_report = vector_index_manager.sync_vector_index(
                    session, force_rebuild=False, settings=cfg
                )
                report.vector_index_status = vec_report.status
                report.indexed_chunk_count = vec_report.indexed_chunks
                report.corpus_hash = vec_report.corpus_hash
                report.warnings.extend(vec_report.warnings)
                if vec_report.status == "failed":
                    report.status = "degraded"
                    report.warnings.append(
                        f"Vector index unavailable ({vec_report.error}). Exact identifier + FTS5/lexical retrieval remain active in degraded mode."
                    )

            ret_status = vector_index_manager.get_retrieval_system_status(session, settings=cfg)
            report.embedding_model_status = "loaded" if ret_status.model_loaded else ("available_unloaded" if ret_status.index_in_sync else "unavailable")
            if ret_status.degraded_mode and report.status == "completed":
                report.status = "degraded"
                for r in ret_status.degraded_reasons:
                    if r not in report.warnings:
                        report.warnings.append(r)

        # Stage I: Runtime 40-question evaluation dataset provisioning (excluded from source-only ZIP)
        if skip_eval_dataset:
            report.evaluation_dataset_status = "skipped"
            report.warnings.append(
                "Evaluation dataset provisioning skipped (--skip-eval-dataset). "
                "Run '.\\.venv\\Scripts\\python.exe scripts\\bootstrap_evaluation_data.py' to download it."
            )
        else:
            scripts_dir = str(Path(__file__).resolve().parent)
            if scripts_dir not in sys.path:
                sys.path.insert(0, scripts_dir)
            from bootstrap_evaluation_data import bootstrap_evaluation_dataset

            eval_res = bootstrap_evaluation_dataset(
                project_root=root,
                allow_download=allow_download and not is_isolated_root,
                check_only=check_only,
            )
            report.evaluation_dataset_status = eval_res.status
            report.evaluation_dataset_cases = eval_res.total_cases
            report.evaluation_dataset_sha256 = eval_res.actual_sha256
            if eval_res.status not in {"present_valid", "downloaded"}:
                if report.status == "completed":
                    report.status = "degraded"
                if eval_res.error:
                    report.warnings.append(eval_res.error)
                if eval_res.recovery:
                    report.warnings.append(f"Evaluation dataset recovery: {eval_res.recovery}")

        return report
    finally:
        if is_isolated_root:
            download_service.MANIFEST_PATH = orig_manifest_path


def _print_human_summary(report: BootstrapReport) -> None:
    print("\nNIYAM Bootstrap & Validation Summary")
    print("=" * 72)
    print(f"Status              : {report.status.upper()}")
    print(f"Project Root        : {report.project_root}")
    print(f"Environment (.env)  : {report.env_status} (gemini_configured={report.gemini_configured})")
    print(f"Official PDFs       : {report.sources_verified}/{report.sources_total} valid")
    print(f"DB Schema Revision  : {report.migration_revision} (newly applied: {len(report.newly_applied_migrations)})")
    print(f"Corpus Records      : {report.document_count} docs, {report.section_count} provisions, {report.chunk_count} chunks")
    print(f"FTS5 Synchronized   : {report.fts5_in_sync}")
    print(f"Embedding Model     : {report.embedding_model_status}")
    print(f"Vector Index Status : {report.vector_index_status} ({report.indexed_chunk_count} indexed chunks)")
    print(
        f"Evaluation Dataset  : {report.evaluation_dataset_status} "
        f"({report.evaluation_dataset_cases} cases"
        + (f", sha256 {report.evaluation_dataset_sha256[:12]}" if report.evaluation_dataset_sha256 else "")
        + ")"
    )
    if report.warnings:
        print("\nWarnings:")
        for w in report.warnings:
            print(f"  - {w}")
    if report.errors:
        print("\nErrors:")
        for e in report.errors:
            print(f"  - {e}")
    print("\nStartup Commands:")
    print("  Backend  (http://127.0.0.1:8000): uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000")
    print("  Frontend (http://localhost:3000) : npm run dev -- --port 3000")


def main() -> int:
    parser = argparse.ArgumentParser(description="NIYAM non-destructive corpus, migration, and index bootstrapper.")
    parser.add_argument("--project-root", type=Path, default=DEFAULT_PROJECT_ROOT)
    parser.add_argument("--skip-download", action="store_true", help="Do not attempt network downloads if PDFs are missing.")
    parser.add_argument("--skip-vector-index", action="store_true", help="Skip ChromaDB/Sentence-Transformers sync (diagnostic only).")
    parser.add_argument("--skip-eval-dataset", action="store_true", help="Skip runtime evaluation dataset download/check (diagnostic only).")
    parser.add_argument("--allow-degraded", action="store_true", help="Allow exit code 0 on degraded diagnostic runs.")
    parser.add_argument("--check-only", action="store_true", help="Verify prerequisites and files without writing DB/indexes.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary.")
    args = parser.parse_args()

    report = run_bootstrap(
        project_root=args.project_root,
        allow_download=not args.skip_download,
        skip_vector_index=args.skip_vector_index,
        skip_eval_dataset=args.skip_eval_dataset,
        check_only=args.check_only,
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        _print_human_summary(report)

    if report.status == "completed":
        return 0
    if report.status == "degraded" and args.allow_degraded:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
