from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy import Engine, inspect, text

from app.database.models import Base


@dataclass(frozen=True)
class MigrationStep:
    revision: str
    description: str


MIGRATIONS: tuple[MigrationStep, ...] = (
    MigrationStep(
        revision="0001_day1_core_tables",
        description="Core statutory documents, sections, chunks, threads, answers, citations, page_extractions, legal_status",
    ),
    MigrationStep(
        revision="0002_day2_fts_state",
        description="FTS5 index synchronization metadata table",
    ),
    MigrationStep(
        revision="0003_day3_claims_and_pins",
        description="Durable AnswerClaim, AnswerClaimCitation, and ThreadPin tables",
    ),
    MigrationStep(
        revision="0004_day4_evaluation_runs",
        description="Day 4 evaluation run metadata index and performance indexes",
    ),
    MigrationStep(
        revision="0005_users_sessions_matters_ownership",
        description="Users, sessions, rate limits, matters, and thread/answer ownership columns",
    ),
    MigrationStep(
        revision="0006_custom_document_upload_metadata",
        description="Document upload visibility, ownership, format, and MIME columns",
    ),
    MigrationStep(
        revision="0007_llm_usage_logs",
        description="Persistent LLM token usage and latency audit table",
    ),
    MigrationStep(
        revision="0008_evaluation_provider_metadata",
        description="Evaluation run provider, model, and user metadata columns",
    ),
)


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ensure_migrations_table(conn) -> None:
    conn.execute(
        text(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "revision TEXT PRIMARY KEY, "
            "description TEXT NOT NULL, "
            "applied_at TEXT NOT NULL)"
        )
    )


def _applied_revisions(conn) -> set[str]:
    rows = conn.execute(text("SELECT revision FROM schema_migrations")).fetchall()
    return {str(r[0]) for r in rows}


def _add_missing_columns(conn, table_name: str, column_defs: list[tuple[str, str]]) -> None:
    if table_name not in set(inspect(conn).get_table_names()):
        return
    cols = {c["name"] for c in inspect(conn).get_columns(table_name)}
    for col_name, ddl in column_defs:
        if col_name not in cols:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {ddl}"))


def _apply_step(conn, engine: Engine, revision: str) -> None:
    existing_tables = set(inspect(conn).get_table_names())

    if revision == "0001_day1_core_tables":
        # Create only base metadata tables cleanly if missing; never drop existing data.
        Base.metadata.create_all(bind=conn)
    elif revision == "0002_day2_fts_state":
        if "fts_sync_state" not in existing_tables:
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS fts_sync_state ("
                    "index_name TEXT NOT NULL, "
                    "entity_id TEXT NOT NULL, "
                    "text_hash TEXT NOT NULL, "
                    "PRIMARY KEY (index_name, entity_id))"
                )
            )
    elif revision == "0003_day3_claims_and_pins":
        # Ensure additive Day 3 tables exist and verify expected ThreadPin columns safely.
        Base.metadata.create_all(bind=conn)
        if "thread_pins" in set(inspect(conn).get_table_names()):
            cols = {c["name"] for c in inspect(conn).get_columns("thread_pins")}
            if "suggestion_only" not in cols:
                conn.execute(
                    text(
                        "ALTER TABLE thread_pins ADD COLUMN suggestion_only BOOLEAN NOT NULL DEFAULT 0"
                    )
                )
    elif revision == "0004_day4_evaluation_runs":
        Base.metadata.create_all(bind=conn)
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS evaluation_runs ("
                "run_id TEXT PRIMARY KEY, "
                "dataset_id TEXT NOT NULL, "
                "dataset_version TEXT NOT NULL, "
                "dataset_sha256 TEXT NOT NULL, "
                "corpus_hash TEXT NOT NULL, "
                "mode TEXT NOT NULL, "
                "status TEXT NOT NULL, "
                "total_cases INTEGER NOT NULL, "
                "passed_cases INTEGER NOT NULL, "
                "failed_cases INTEGER NOT NULL, "
                "skipped_cases INTEGER NOT NULL, "
                "error_cases INTEGER NOT NULL, "
                "report_path TEXT NOT NULL, "
                "started_at TEXT NOT NULL, "
                "completed_at TEXT NOT NULL)"
            )
        )
        conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_answers_thread_created "
                "ON answers (thread_id, created_at)"
            )
        )
    elif revision == "0005_users_sessions_matters_ownership":
        Base.metadata.create_all(bind=conn)
        _add_missing_columns(
            conn,
            "threads",
            [
                ("owner_user_id", "VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL"),
                ("matter_id", "VARCHAR(36) REFERENCES matters(id) ON DELETE SET NULL"),
            ],
        )
        _add_missing_columns(
            conn,
            "answers",
            [
                ("user_id", "VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL"),
                ("matter_id", "VARCHAR(36) REFERENCES matters(id) ON DELETE SET NULL"),
            ],
        )
        conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_threads_owner_user_id ON threads (owner_user_id)")
        )
        conn.execute(
            text("CREATE INDEX IF NOT EXISTS ix_threads_matter_id ON threads (matter_id)")
        )
    elif revision == "0006_custom_document_upload_metadata":
        Base.metadata.create_all(bind=conn)
        _add_missing_columns(
            conn,
            "documents",
            [
                ("is_custom_upload", "BOOLEAN NOT NULL DEFAULT 0"),
                ("visibility", "VARCHAR(24) NOT NULL DEFAULT 'corpus'"),
                ("uploaded_by_user_id", "VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL"),
                ("source_format", "VARCHAR(20) NOT NULL DEFAULT 'pdf'"),
                ("mime_type", "VARCHAR(120)"),
            ],
        )
    elif revision == "0007_llm_usage_logs":
        Base.metadata.create_all(bind=conn)
    elif revision == "0008_evaluation_provider_metadata":
        Base.metadata.create_all(bind=conn)
        _add_missing_columns(
            conn,
            "evaluation_runs",
            [
                ("triggered_by_user_id", "VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL"),
                ("provider", "VARCHAR(48)"),
                ("model_name", "VARCHAR(160)"),
            ],
        )
    else:
        raise ValueError(f"Unknown migration revision '{revision}'")

    if engine.dialect.name == "sqlite":
        fk_violations = conn.execute(text("PRAGMA foreign_key_check")).fetchall()
        if fk_violations:
            raise RuntimeError(f"Foreign key integrity check failed during {revision}: {fk_violations}")


def upgrade_database(target_engine: Engine) -> list[str]:
    """
    Idempotently apply pending schema revisions inside atomic transactions.
    Never deletes tables or overwrites existing rows.
    Returns list of revisions newly applied in this call.
    """
    newly_applied: list[str] = []
    with target_engine.begin() as conn:
        _ensure_migrations_table(conn)
        applied = _applied_revisions(conn)

    for step in MIGRATIONS:
        if step.revision in applied:
            continue
        with target_engine.begin() as conn:
            _ensure_migrations_table(conn)
            if step.revision in _applied_revisions(conn):
                continue
            _apply_step(conn, target_engine, step.revision)
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (revision, description, applied_at) "
                    "VALUES (:rev, :desc, :ts)"
                ),
                {"rev": step.revision, "desc": step.description, "ts": _utc_iso()},
            )
            newly_applied.append(step.revision)

    return newly_applied


def get_migration_status(target_engine: Engine) -> dict[str, object]:
    """Inspect applied and pending schema revisions cleanly."""
    with target_engine.connect() as conn:
        tables = set(inspect(conn).get_table_names())
        if "schema_migrations" in tables:
            applied_rows = conn.execute(
                text("SELECT revision, description, applied_at FROM schema_migrations ORDER BY revision")
            ).fetchall()
        else:
            applied_rows = []
    applied_map = {str(r[0]): str(r[2]) for r in applied_rows}
    pending = [step.revision for step in MIGRATIONS if step.revision not in applied_map]
    return {
        "current_revision": MIGRATIONS[-1].revision if not pending else (max(applied_map) if applied_map else None),
        "applied_revisions": [
            {"revision": str(r[0]), "description": str(r[1]), "applied_at": str(r[2])}
            for r in applied_rows
        ],
        "pending_revisions": pending,
        "up_to_date": len(pending) == 0,
        "table_count": len(tables),
    }
