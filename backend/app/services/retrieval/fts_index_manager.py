from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class FtsSyncReport:
    fts5_available: bool
    sections_inserted: int = 0
    sections_updated: int = 0
    sections_deleted: int = 0
    chunks_inserted: int = 0
    chunks_updated: int = 0
    chunks_deleted: int = 0
    rebuilt: bool = False
    error: str | None = None


@dataclass(frozen=True)
class FtsStatusReport:
    fts5_available: bool
    sections_indexed: int
    sections_expected: int
    chunks_indexed: int
    chunks_expected: int
    in_sync: bool
    reason: str | None = None


def is_fts5_available(session: Session) -> bool:
    """Check whether SQLite supports FTS5 without modifying caller transactions."""
    bind = session.get_bind()
    if bind is None or bind.dialect.name != "sqlite":
        return False
    try:
        val = session.execute(text("SELECT sqlite_compileoption_used('ENABLE_FTS5')")).scalar()
        return bool(val)
    except SQLAlchemyError:
        return False


def ensure_fts_schema(session: Session) -> bool:
    """Create FTS5 virtual tables and hash tracking state inside the active transaction."""
    if not is_fts5_available(session):
        return False
    session.execute(
        text(
            "CREATE VIRTUAL TABLE IF NOT EXISTS sections_fts "
            "USING fts5(section_id UNINDEXED, document_id UNINDEXED, provision_number, heading, full_text)"
        )
    )
    session.execute(
        text(
            "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts "
            "USING fts5(chunk_id UNINDEXED, section_id UNINDEXED, document_id UNINDEXED, provision_number, heading, chunk_text)"
        )
    )
    session.execute(
        text(
            "CREATE TABLE IF NOT EXISTS fts_sync_state ("
            "index_name TEXT NOT NULL, "
            "entity_id TEXT NOT NULL, "
            "text_hash TEXT NOT NULL, "
            "PRIMARY KEY (index_name, entity_id))"
        )
    )
    return True


def _sync_sections_in_tx(session: Session) -> tuple[int, int, int]:
    current_rows = session.execute(
        text(
            "SELECT id, document_id, provision_number, COALESCE(heading, ''), full_text, text_hash "
            "FROM sections"
        )
    ).fetchall()
    current_map = {str(r[0]): r for r in current_rows}

    tracked_rows = session.execute(
        text("SELECT entity_id, text_hash FROM fts_sync_state WHERE index_name = 'sections_fts'")
    ).fetchall()
    tracked_map = {str(r[0]): str(r[1]) for r in tracked_rows}

    inserted = 0
    updated = 0
    deleted = 0

    for old_id in set(tracked_map) - set(current_map):
        session.execute(text("DELETE FROM sections_fts WHERE section_id = :sid"), {"sid": old_id})
        session.execute(
            text("DELETE FROM fts_sync_state WHERE index_name = 'sections_fts' AND entity_id = :sid"),
            {"sid": old_id},
        )
        deleted += 1

    for sid, row in current_map.items():
        text_hash = str(row[5])
        if sid not in tracked_map:
            session.execute(
                text(
                    "INSERT INTO sections_fts(section_id, document_id, provision_number, heading, full_text) "
                    "VALUES (:sid, :did, :pnum, :head, :ft)"
                ),
                {"sid": sid, "did": row[1], "pnum": row[2], "head": row[3], "ft": row[4]},
            )
            session.execute(
                text(
                    "INSERT INTO fts_sync_state(index_name, entity_id, text_hash) "
                    "VALUES ('sections_fts', :sid, :th)"
                ),
                {"sid": sid, "th": text_hash},
            )
            inserted += 1
        elif tracked_map[sid] != text_hash:
            session.execute(text("DELETE FROM sections_fts WHERE section_id = :sid"), {"sid": sid})
            session.execute(
                text(
                    "INSERT INTO sections_fts(section_id, document_id, provision_number, heading, full_text) "
                    "VALUES (:sid, :did, :pnum, :head, :ft)"
                ),
                {"sid": sid, "did": row[1], "pnum": row[2], "head": row[3], "ft": row[4]},
            )
            session.execute(
                text(
                    "UPDATE fts_sync_state SET text_hash = :th "
                    "WHERE index_name = 'sections_fts' AND entity_id = :sid"
                ),
                {"sid": sid, "th": text_hash},
            )
            updated += 1

    return inserted, updated, deleted


def _sync_chunks_in_tx(session: Session) -> tuple[int, int, int]:
    current_rows = session.execute(
        text(
            "SELECT c.id, c.section_id, c.document_id, s.provision_number, COALESCE(s.heading, ''), c.text, c.text_hash "
            "FROM chunks c JOIN sections s ON s.id = c.section_id"
        )
    ).fetchall()
    current_map = {str(r[0]): r for r in current_rows}

    tracked_rows = session.execute(
        text("SELECT entity_id, text_hash FROM fts_sync_state WHERE index_name = 'chunks_fts'")
    ).fetchall()
    tracked_map = {str(r[0]): str(r[1]) for r in tracked_rows}

    inserted = 0
    updated = 0
    deleted = 0

    for old_id in set(tracked_map) - set(current_map):
        session.execute(text("DELETE FROM chunks_fts WHERE chunk_id = :cid"), {"cid": old_id})
        session.execute(
            text("DELETE FROM fts_sync_state WHERE index_name = 'chunks_fts' AND entity_id = :cid"),
            {"cid": old_id},
        )
        deleted += 1

    for cid, row in current_map.items():
        text_hash = str(row[6])
        if cid not in tracked_map:
            session.execute(
                text(
                    "INSERT INTO chunks_fts(chunk_id, section_id, document_id, provision_number, heading, chunk_text) "
                    "VALUES (:cid, :sid, :did, :pnum, :head, :ct)"
                ),
                {
                    "cid": cid,
                    "sid": row[1],
                    "did": row[2],
                    "pnum": row[3],
                    "head": row[4],
                    "ct": row[5],
                },
            )
            session.execute(
                text(
                    "INSERT INTO fts_sync_state(index_name, entity_id, text_hash) "
                    "VALUES ('chunks_fts', :cid, :th)"
                ),
                {"cid": cid, "th": text_hash},
            )
            inserted += 1
        elif tracked_map[cid] != text_hash:
            session.execute(text("DELETE FROM chunks_fts WHERE chunk_id = :cid"), {"cid": cid})
            session.execute(
                text(
                    "INSERT INTO chunks_fts(chunk_id, section_id, document_id, provision_number, heading, chunk_text) "
                    "VALUES (:cid, :sid, :did, :pnum, :head, :ct)"
                ),
                {
                    "cid": cid,
                    "sid": row[1],
                    "did": row[2],
                    "pnum": row[3],
                    "head": row[4],
                    "ct": row[5],
                },
            )
            session.execute(
                text(
                    "UPDATE fts_sync_state SET text_hash = :th "
                    "WHERE index_name = 'chunks_fts' AND entity_id = :cid"
                ),
                {"cid": cid, "th": text_hash},
            )
            updated += 1

    return inserted, updated, deleted


def sync_fts_in_transaction(session: Session) -> FtsSyncReport:
    """Synchronize sections_fts and chunks_fts inside the caller's existing transaction (no commit)."""
    if not is_fts5_available(session):
        return FtsSyncReport(fts5_available=False)

    ensure_fts_schema(session)
    # Detect interrupted/pre-existing out-of-sync FTS tables where state table was empty or stale
    sec_fts_cnt = int(session.execute(text("SELECT COUNT(*) FROM sections_fts")).scalar() or 0)
    sec_state_cnt = int(
        session.execute(
            text("SELECT COUNT(*) FROM fts_sync_state WHERE index_name = 'sections_fts'")
        ).scalar()
        or 0
    )
    chk_fts_cnt = int(session.execute(text("SELECT COUNT(*) FROM chunks_fts")).scalar() or 0)
    chk_state_cnt = int(
        session.execute(
            text("SELECT COUNT(*) FROM fts_sync_state WHERE index_name = 'chunks_fts'")
        ).scalar()
        or 0
    )

    rebuilt = False
    if sec_fts_cnt != sec_state_cnt or chk_fts_cnt != chk_state_cnt:
        session.execute(text("DELETE FROM sections_fts"))
        session.execute(text("DELETE FROM chunks_fts"))
        session.execute(text("DELETE FROM fts_sync_state"))
        rebuilt = True

    s_ins, s_upd, s_del = _sync_sections_in_tx(session)
    c_ins, c_upd, c_del = _sync_chunks_in_tx(session)
    return FtsSyncReport(
        fts5_available=True,
        sections_inserted=s_ins,
        sections_updated=s_upd,
        sections_deleted=s_del,
        chunks_inserted=c_ins,
        chunks_updated=c_upd,
        chunks_deleted=c_del,
        rebuilt=rebuilt,
    )


def sync_fts_indexes(session: Session) -> FtsSyncReport:
    """Controlled synchronization owning its commit/rollback boundary."""
    try:
        report = sync_fts_in_transaction(session)
        if report.fts5_available:
            session.commit()
        return report
    except SQLAlchemyError as exc:
        session.rollback()
        return FtsSyncReport(fts5_available=False, error=str(exc))


def rebuild_fts_indexes(session: Session) -> FtsSyncReport:
    """Force full rebuild of sections_fts and chunks_fts from SQLite authoritative tables."""
    if not is_fts5_available(session):
        return FtsSyncReport(fts5_available=False)
    try:
        ensure_fts_schema(session)
        session.execute(text("DELETE FROM sections_fts"))
        session.execute(text("DELETE FROM chunks_fts"))
        session.execute(text("DELETE FROM fts_sync_state"))
        s_ins, s_upd, s_del = _sync_sections_in_tx(session)
        c_ins, c_upd, c_del = _sync_chunks_in_tx(session)
        session.commit()
        return FtsSyncReport(
            fts5_available=True,
            sections_inserted=s_ins,
            sections_updated=s_upd,
            sections_deleted=s_del,
            chunks_inserted=c_ins,
            chunks_updated=c_upd,
            chunks_deleted=c_del,
            rebuilt=True,
        )
    except SQLAlchemyError as exc:
        session.rollback()
        return FtsSyncReport(fts5_available=False, error=str(exc))


def get_fts_status(session: Session) -> FtsStatusReport:
    """Read-only verification of FTS5 index consistency without mutating the database."""
    if not is_fts5_available(session):
        return FtsStatusReport(
            fts5_available=False,
            sections_indexed=0,
            sections_expected=0,
            chunks_indexed=0,
            chunks_expected=0,
            in_sync=False,
            reason="SQLite FTS5 is not compiled or non-SQLite dialect",
        )
    try:
        sec_expected = int(session.execute(text("SELECT COUNT(*) FROM sections")).scalar() or 0)
        chk_expected = int(session.execute(text("SELECT COUNT(*) FROM chunks")).scalar() or 0)

        existing_tables = {
            str(row[0])
            for row in session.execute(
                text("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')")
            ).fetchall()
        }
        if not {"sections_fts", "chunks_fts", "fts_sync_state"}.issubset(existing_tables):
            return FtsStatusReport(
                fts5_available=True,
                sections_indexed=0,
                sections_expected=sec_expected,
                chunks_indexed=0,
                chunks_expected=chk_expected,
                in_sync=False,
                reason="FTS5 tables or sync state table missing",
            )

        sec_indexed = int(session.execute(text("SELECT COUNT(*) FROM sections_fts")).scalar() or 0)
        chk_indexed = int(session.execute(text("SELECT COUNT(*) FROM chunks_fts")).scalar() or 0)

        sec_hash_mismatches = int(
            session.execute(
                text(
                    "SELECT COUNT(*) FROM sections s "
                    "LEFT JOIN fts_sync_state st "
                    "  ON st.index_name = 'sections_fts' AND st.entity_id = s.id "
                    "WHERE st.text_hash IS NULL OR st.text_hash != s.text_hash"
                )
            ).scalar()
            or 0
        )
        chk_hash_mismatches = int(
            session.execute(
                text(
                    "SELECT COUNT(*) FROM chunks c "
                    "LEFT JOIN fts_sync_state st "
                    "  ON st.index_name = 'chunks_fts' AND st.entity_id = c.id "
                    "WHERE st.text_hash IS NULL OR st.text_hash != c.text_hash"
                )
            ).scalar()
            or 0
        )

        in_sync = (
            sec_indexed == sec_expected
            and chk_indexed == chk_expected
            and sec_hash_mismatches == 0
            and chk_hash_mismatches == 0
        )
        reason = None
        if not in_sync:
            reason = (
                f"Mismatch detected (sections={sec_indexed}/{sec_expected}, "
                f"chunks={chk_indexed}/{chk_expected}, "
                f"hash_mismatches={sec_hash_mismatches + chk_hash_mismatches})"
            )
        return FtsStatusReport(
            fts5_available=True,
            sections_indexed=sec_indexed,
            sections_expected=sec_expected,
            chunks_indexed=chk_indexed,
            chunks_expected=chk_expected,
            in_sync=in_sync,
            reason=reason,
        )
    except SQLAlchemyError as exc:
        return FtsStatusReport(
            fts5_available=False,
            sections_indexed=0,
            sections_expected=0,
            chunks_indexed=0,
            chunks_expected=0,
            in_sync=False,
            reason=str(exc),
        )
