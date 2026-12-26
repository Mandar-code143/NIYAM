from __future__ import annotations

import sys
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy.orm import Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.database import create_database_engine, init_database


@pytest.fixture(autouse=True)
def _isolate_tests_from_env_demo_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure local .env NIYAM_DEMO_MODE=true cannot break normal setup/auth tests.

    Tests that exercise demo mode explicitly call monkeypatch.setenv('NIYAM_DEMO_MODE', 'true').
    """
    monkeypatch.setenv("NIYAM_DEMO_MODE", "false")


@pytest.fixture()
def db_session(tmp_path: Path) -> Session:
    db_file = tmp_path / "test_niyam.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)
    with SessionFactory() as session:
        yield session
    engine.dispose()


def create_synthetic_pdf(path: Path, pages_text: list[str], rotate_page_idx: int | None = None) -> Path:
    doc = pymupdf.open()
    for idx, text in enumerate(pages_text):
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=10)
        if rotate_page_idx is not None and idx == rotate_page_idx:
            page.set_rotation(90)
    doc.save(path)
    doc.close()
    return path


@pytest.fixture()
def pdf_factory():
    return create_synthetic_pdf
