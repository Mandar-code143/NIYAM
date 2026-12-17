from __future__ import annotations

from dataclasses import dataclass
import logging
import threading
import time
from typing import Any, Callable

import numpy as np

from app.config import Settings, get_settings

logger = logging.getLogger("niyam.embeddings")
INDEX_COMPATIBILITY_VERSION = "v1"


class EmbeddingServiceError(RuntimeError):
    """Raised when the local embedding model cannot be loaded or fails to encode."""


@dataclass(frozen=True)
class EmbeddingModelInfo:
    model_name: str
    model_revision: str | None
    dimension: int | None
    device: str
    normalize: bool
    library_version: str
    index_compatibility_version: str
    loaded: bool
    load_time_ms: float | None = None
    error: str | None = None


def _default_model_loader(model_name: str, device: str) -> Any:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:
        raise EmbeddingServiceError(
            "sentence-transformers is not installed. Run: pip install -r backend/requirements.txt"
        ) from exc

    # Prefer local HuggingFace cache first so offline/sandboxed runs avoid slow network retries.
    try:
        return SentenceTransformer(model_name, device=device, local_files_only=True)
    except Exception:
        pass

    try:
        return SentenceTransformer(model_name, device=device)
    except Exception as exc:
        raise EmbeddingServiceError(
            f"Failed to load embedding model '{model_name}' on device '{device}': {exc}"
        ) from exc


def _get_library_version() -> str:
    try:
        import sentence_transformers

        return str(getattr(sentence_transformers, "__version__", "unknown"))
    except ImportError:
        return "not_installed"


def _extract_model_revision(model: Any) -> str | None:
    try:
        first_mod = model[0]
        auto_model = getattr(first_mod, "auto_model", None)
        cfg = getattr(auto_model, "config", None)
        commit_hash = getattr(cfg, "_commit_hash", None)
        if commit_hash:
            return str(commit_hash)
    except Exception:
        pass
    return None


class EmbeddingService:
    """Thread-safe singleton-backed local Sentence-Transformers embedding service."""

    def __init__(
        self,
        model_name: str | None = None,
        device: str | None = None,
        batch_size: int | None = None,
        normalize: bool | None = None,
        model_loader: Callable[[str, str], Any] | None = None,
        settings: Settings | None = None,
    ) -> None:
        cfg = settings or get_settings()
        self.model_name = model_name or cfg.embedding_model
        self.device = device or cfg.embedding_device
        self.batch_size = batch_size if batch_size is not None else cfg.embedding_batch_size
        self.normalize = normalize if normalize is not None else cfg.embedding_normalize
        self._loader = model_loader or _default_model_loader
        self._lock = threading.Lock()
        self._model: Any | None = None
        self._dimension: int | None = None
        self._revision: str | None = None
        self._load_time_ms: float | None = None
        self._last_error: str | None = None

    @property
    def is_loaded(self) -> bool:
        return self._model is not None

    def _ensure_loaded(self) -> Any:
        if self._model is not None:
            return self._model
        with self._lock:
            if self._model is not None:
                return self._model
            t0 = time.perf_counter()
            try:
                model = self._loader(self.model_name, self.device)
                dim_fn = getattr(model, "get_embedding_dimension", None) or getattr(
                    model, "get_sentence_embedding_dimension", None
                )
                dim = dim_fn() if callable(dim_fn) else None
                if not isinstance(dim, int) or dim <= 0:
                    raise EmbeddingServiceError(
                        f"Invalid embedding dimension '{dim}' returned by model '{self.model_name}'"
                    )
                self._model = model
                self._dimension = dim
                self._revision = _extract_model_revision(model)
                self._load_time_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                self._last_error = None
                logger.info(
                    "Loaded embedding model %s (dim=%d, device=%s) in %.1f ms",
                    self.model_name,
                    self._dimension,
                    self.device,
                    self._load_time_ms,
                )
                return self._model
            except EmbeddingServiceError as exc:
                self._last_error = str(exc)
                raise
            except Exception as exc:
                msg = f"Unexpected error initializing embedding model '{self.model_name}': {exc}"
                self._last_error = msg
                raise EmbeddingServiceError(msg) from exc

    def get_dimension(self) -> int:
        self._ensure_loaded()
        assert self._dimension is not None
        return self._dimension

    def get_info(self, load_if_needed: bool = False) -> EmbeddingModelInfo:
        if load_if_needed and self._model is None:
            try:
                self._ensure_loaded()
            except EmbeddingServiceError:
                pass
        return EmbeddingModelInfo(
            model_name=self.model_name,
            model_revision=self._revision,
            dimension=self._dimension,
            device=self.device,
            normalize=self.normalize,
            library_version=_get_library_version(),
            index_compatibility_version=INDEX_COMPATIBILITY_VERSION,
            loaded=self._model is not None,
            load_time_ms=self._load_time_ms,
            error=self._last_error,
        )

    def _validate_and_format_vectors(self, raw_vectors: Any, expected_count: int) -> list[list[float]]:
        arr = np.asarray(raw_vectors, dtype=np.float32)
        if arr.ndim == 1 and expected_count == 1:
            arr = arr.reshape(1, -1)
        if arr.ndim != 2 or arr.shape[0] != expected_count:
            raise EmbeddingServiceError(
                f"Expected ({expected_count}, D) embedding matrix, got shape {arr.shape}"
            )
        expected_dim = self.get_dimension()
        if arr.shape[1] != expected_dim:
            raise EmbeddingServiceError(
                f"Embedding dimension mismatch: expected {expected_dim}, got {arr.shape[1]}"
            )
        if self.normalize:
            norms = np.linalg.norm(arr, axis=1, keepdims=True)
            safe_norms = np.where(norms == 0, 1.0, norms)
            arr = arr / safe_norms
        return arr.tolist()

    def encode_document(self, texts: list[str]) -> list[list[float]]:
        """Batch-encode statutory document/chunk passages into normalized vectors."""
        if not isinstance(texts, list):
            raise ValueError("texts must be a list of strings")
        if not texts:
            return []
        cleaned: list[str] = []
        for idx, item in enumerate(texts):
            if not isinstance(item, str) or not item.strip():
                raise ValueError(f"Document text at index {idx} must be a non-empty string")
            cleaned.append(item.strip())

        model = self._ensure_loaded()
        with self._lock:
            encode_fn = getattr(model, "encode_document", None)
            if callable(encode_fn):
                raw = encode_fn(
                    cleaned,
                    batch_size=self.batch_size,
                    normalize_embeddings=self.normalize,
                    show_progress_bar=False,
                )
            else:
                raw = model.encode(
                    cleaned,
                    batch_size=self.batch_size,
                    normalize_embeddings=self.normalize,
                    show_progress_bar=False,
                )
        return self._validate_and_format_vectors(raw, expected_count=len(cleaned))

    def encode_query(self, query: str) -> list[float]:
        """Encode a single user legal query into a retrieval vector compatible with document vectors."""
        if not isinstance(query, str) or not query.strip():
            raise ValueError("Query must be a non-empty string")
        cleaned = query.strip()

        model = self._ensure_loaded()
        with self._lock:
            encode_fn = getattr(model, "encode_query", None)
            if callable(encode_fn):
                raw = encode_fn(
                    cleaned,
                    normalize_embeddings=self.normalize,
                    show_progress_bar=False,
                )
            else:
                raw = model.encode(
                    [cleaned],
                    batch_size=1,
                    normalize_embeddings=self.normalize,
                    show_progress_bar=False,
                )
        vectors = self._validate_and_format_vectors(raw, expected_count=1)
        return vectors[0]


_PROCESS_LOCK = threading.Lock()
_SHARED_SERVICE: EmbeddingService | None = None


def get_embedding_service(settings: Settings | None = None) -> EmbeddingService:
    """Return a process-wide reusable EmbeddingService matching configured settings."""
    global _SHARED_SERVICE
    cfg = settings or get_settings()
    with _PROCESS_LOCK:
        if (
            _SHARED_SERVICE is None
            or _SHARED_SERVICE.model_name != cfg.embedding_model
            or _SHARED_SERVICE.device != cfg.embedding_device
            or _SHARED_SERVICE.normalize != cfg.embedding_normalize
        ):
            _SHARED_SERVICE = EmbeddingService(settings=cfg)
        return _SHARED_SERVICE
