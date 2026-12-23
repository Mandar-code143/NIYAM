from __future__ import annotations

import os

import pytest

from app.config import get_settings
from app.database.database import SessionLocal
from app.services.research_pipeline import run_research_query


@pytest.mark.skipif(
    not (os.getenv("GEMINI_API_KEY") and os.getenv("RUN_LIVE_GEMINI_TESTS") == "1"),
    reason="Set GEMINI_API_KEY and RUN_LIVE_GEMINI_TESTS=1 to run live paid Gemini integration tests",
)
def test_live_gemini_section_43a_research() -> None:
    settings = get_settings()
    with SessionLocal() as session:
        response = run_research_query(
            session=session,
            question="What does Section 43A of the Information Technology Act deal with?",
            settings=settings,
        )
    assert response.answerable is True
    assert any(c.section_id == "IT_ACT_2000_S43A" for c in response.citations)
