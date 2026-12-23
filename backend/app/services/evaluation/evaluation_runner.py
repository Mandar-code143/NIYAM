from __future__ import annotations

from pathlib import Path
import threading
from typing import Any

from sqlalchemy.orm import Session

from app.config import Settings
from app.services.evaluation.evaluation_store import DEFAULT_EVALUATIONS_DIR, EvaluationStore
from app.services.evaluation.evaluator import DEFAULT_EVAL_FIXTURE, run_evaluation_suite
from app.services.generation.gemini_service import LLMGenerator
from app.services.retrieval.embedding_service import EmbeddingService
from app.services.retrieval.vector_store import VectorStore


class EvaluationCoordinator:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running = False
        self._active_mode: str | None = None

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def active_mode(self) -> str | None:
        return self._active_mode

    def execute_and_persist(
        self,
        *,
        session: Session,
        mode: str = "retrieval_only",
        case_ids: list[str] | None = None,
        include_llm: bool = False,
        enable_semantic: bool = True,
        fixture_path: Path = DEFAULT_EVAL_FIXTURE,
        reports_dir: Path = DEFAULT_EVALUATIONS_DIR,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStore | None = None,
        llm_service: LLMGenerator | None = None,
        settings: Settings | None = None,
        triggered_by_user_id: str | None = None,
        inter_case_delay_seconds: float = 0.0,
    ) -> dict[str, Any]:
        with self._lock:
            if self._running:
                raise RuntimeError("An evaluation run is already in progress")
            self._running = True
            self._active_mode = mode

        try:
            report = run_evaluation_suite(
                session=session,
                mode=mode,
                case_ids=case_ids,
                include_llm=include_llm,
                enable_semantic=enable_semantic,
                fixture_path=fixture_path,
                embedding_service=embedding_service,
                vector_store=vector_store,
                llm_service=llm_service,
                settings=settings,
                triggered_by_user_id=triggered_by_user_id,
                inter_case_delay_seconds=inter_case_delay_seconds,
            )
            store = EvaluationStore(reports_dir=reports_dir)
            store.save_run(session, report)
            return report
        finally:
            with self._lock:
                self._running = False
                self._active_mode = None


evaluation_coordinator = EvaluationCoordinator()
