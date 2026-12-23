from __future__ import annotations

import json
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database.models import Document, LlmUsageLog, Section
from app.services.generation.llm_provider import (
    ConfiguredLlmService,
    mask_api_key,
    validate_llm_configuration,
)
from app.services.research_pipeline import run_research_query


def _seed_min_corpus(session: Session) -> None:
    doc = Document(
        id="IT_ACT_2000",
        title="Information Technology Act, 2000",
        short_title="IT Act, 2000",
        document_type="act",
        jurisdiction="India",
        year=2000,
        issuing_authority="MeitY",
        official_url="https://indiacode.gov.in/handle/123456789/496511",
        ingestion_status="completed",
        extraction_status="completed",
        page_count=44,
    )
    sec = Section(
        id="IT_ACT_2000_S43A",
        document_id="IT_ACT_2000",
        provision_type="section",
        provision_number="43A",
        heading="Compensation for failure to protect data",
        full_text=(
            "Where a body corporate handling sensitive personal data is negligent in maintaining "
            "reasonable security practices and procedures, it shall be liable to pay damages."
        ),
        hierarchy_path="CHAPTER IX / SECTION 43A",
        page_start=21,
        page_end=22,
        parse_status="parsed",
        parse_confidence=0.95,
        text_hash="s43a" * 16,
    )
    session.add_all([doc, sec])
    session.commit()


def test_provider_validation_and_key_masking() -> None:
    assert mask_api_key("AIzaSySuperSecretValue1234") == "AIza...1234"
    assert mask_api_key(None) is None

    bad_prov = validate_llm_configuration(
        Settings(database_url="sqlite:///:memory:", gemini_api_key=None, gemini_model="m", cors_origins=(), llm_provider="unknown")
    )
    assert bad_prov.config_valid is False

    missing_base = validate_llm_configuration(
        Settings(
            database_url="sqlite:///:memory:",
            gemini_api_key=None,
            gemini_model="m",
            cors_origins=(),
            llm_provider="openai_compatible",
            llm_model="gpt-4o-mini",
            llm_api_key="sk-test-12345678",
        )
    )
    assert missing_base.config_valid is False
    assert "LLM_BASE_URL" in (missing_base.config_error or "")

    local_ok = validate_llm_configuration(
        Settings(
            database_url="sqlite:///:memory:",
            gemini_api_key=None,
            gemini_model="",
            cors_origins=(),
            llm_provider="local_openai",
            llm_base_url="http://127.0.0.1:11434/v1",
            llm_model="llama3.1",
            llm_api_key=None,
        )
    )
    assert local_ok.config_valid is True
    assert local_ok.configured is True


def test_openai_compatible_provider_usage_and_null_tokens(db_session: Session, monkeypatch) -> None:
    _seed_min_corpus(db_session)

    # 1. Mock OpenAI-compatible client WITH explicit token usage
    class _FakeCompletionsWithUsage:
        def create(self, **kwargs):
            payload = {
                "answerable": True,
                "answer": "Section 43A imposes damages for negligent security practices.",
                "claims": [{"text": "Negligent handling triggers compensation.", "citation_ids": ["IT_ACT_2000_S43A"]}],
                "citations": [{"section_id": "IT_ACT_2000_S43A"}],
                "refusal_reason": None,
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
                usage=SimpleNamespace(prompt_tokens=110, completion_tokens=45, total_tokens=155),
            )

    class _FakeOpenAIClientWithUsage:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=_FakeCompletionsWithUsage())

    import openai

    monkeypatch.setattr(openai, "OpenAI", _FakeOpenAIClientWithUsage)
    cfg = Settings(
        database_url="sqlite:///:memory:",
        gemini_api_key=None,
        gemini_model="",
        cors_origins=(),
        llm_provider="openai_compatible",
        llm_base_url="https://api.example.com/v1",
        llm_api_key="sk-test-key-999999",
        llm_model="mock-legal-model",
    )

    resp = run_research_query(
        session=db_session,
        question="What does Section 43A of the IT Act deal with?",
        enable_semantic=False,
        llm_service=ConfiguredLlmService(cfg),
        settings=cfg,
    )
    assert resp.answerable is True
    assert resp.citations[0].section_id == "IT_ACT_2000_S43A"

    logs = list(db_session.scalars(select(LlmUsageLog)).all())
    assert len(logs) == 1
    assert logs[0].provider == "openai_compatible"
    assert logs[0].prompt_tokens == 110
    assert logs[0].total_tokens == 155
    assert logs[0].success is True

    # 2. Local endpoint WITHOUT token usage metadata must store NULL (None), NEVER fake 0
    class _FakeCompletionsNoUsage:
        def create(self, **kwargs):
            payload = {
                "answerable": True,
                "answer": "Section 43A requires reasonable security practices.",
                "claims": [{"text": "Body corporate liability applies.", "citation_ids": ["IT_ACT_2000_S43A"]}],
                "citations": [{"section_id": "IT_ACT_2000_S43A"}],
                "refusal_reason": None,
            }
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))],
                usage=None,
            )

    class _FakeLocalClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=_FakeCompletionsNoUsage())

    monkeypatch.setattr(openai, "OpenAI", _FakeLocalClient)
    local_cfg = Settings(
        database_url="sqlite:///:memory:",
        gemini_api_key=None,
        gemini_model="",
        cors_origins=(),
        llm_provider="local_openai",
        llm_base_url="http://127.0.0.1:11434/v1",
        llm_model="local-qwen",
        llm_api_key=None,
    )
    run_research_query(
        session=db_session,
        question="What does Section 43A say?",
        enable_semantic=False,
        llm_service=ConfiguredLlmService(local_cfg),
        settings=local_cfg,
    )
    all_logs = list(db_session.scalars(select(LlmUsageLog).order_by(LlmUsageLog.created_at.asc())).all())
    assert len(all_logs) == 2
    assert all_logs[1].prompt_tokens is None
    assert all_logs[1].completion_tokens is None
    assert all_logs[1].total_tokens is None

    # 3. Timeout failure recorded cleanly as failed usage log
    class _FakeCompletionsTimeout:
        def create(self, **kwargs):
            raise openai.APITimeoutError(request=None)  # type: ignore[arg-type]

    class _FakeTimeoutClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=_FakeCompletionsTimeout())

    monkeypatch.setattr(openai, "OpenAI", _FakeTimeoutClient)
    fail_resp = run_research_query(
        session=db_session,
        question="Explain Section 43A damages.",
        enable_semantic=False,
        llm_service=ConfiguredLlmService(local_cfg),
        settings=local_cfg,
    )
    assert fail_resp.answerable is False
    assert fail_resp.processing["status"] == "generation_error"

    all_logs = list(db_session.scalars(select(LlmUsageLog).order_by(LlmUsageLog.created_at.asc())).all())
    assert len(all_logs) == 3
    assert all_logs[2].success is False
    assert all_logs[2].error_category == "timeout"
