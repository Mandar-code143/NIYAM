from __future__ import annotations

import numpy as np
import pytest

from app.services.retrieval.embedding_service import EmbeddingService, EmbeddingServiceError


class _FakeModel:
    def __init__(self, dim: int = 8) -> None:
        self.dim = dim
        self.doc_calls = 0
        self.query_calls = 0

    def get_embedding_dimension(self) -> int:
        return self.dim

    def encode_document(self, texts, batch_size=32, normalize_embeddings=True, show_progress_bar=False):
        self.doc_calls += 1
        vecs = np.zeros((len(texts), self.dim), dtype=np.float32)
        for i, txt in enumerate(texts):
            vecs[i, len(txt) % self.dim] = 1.0
            vecs[i, 0] += 0.5
        if normalize_embeddings:
            vecs = vecs / np.linalg.norm(vecs, axis=1, keepdims=True)
        return vecs

    def encode_query(self, query, normalize_embeddings=True, show_progress_bar=False):
        self.query_calls += 1
        vec = np.zeros((self.dim,), dtype=np.float32)
        vec[len(query) % self.dim] = 1.0
        vec[0] += 0.5
        if normalize_embeddings:
            vec = vec / np.linalg.norm(vec)
        return vec


def test_embedding_service_singleton_load_and_encode() -> None:
    load_count = 0
    fake = _FakeModel(dim=12)

    def loader(_name: str, _device: str):
        nonlocal load_count
        load_count += 1
        return fake

    svc = EmbeddingService(model_name="fake/model", device="cpu", normalize=True, model_loader=loader)
    doc_vecs = svc.encode_document(["Section 43A text", "Rule 3 sensitive data"])
    q_vec = svc.encode_query("Section 43A text")

    assert load_count == 1
    assert svc.get_dimension() == 12
    assert len(doc_vecs) == 2
    assert len(doc_vecs[0]) == 12
    assert len(q_vec) == 12
    assert pytest.approx(float(np.linalg.norm(q_vec)), abs=1e-4) == 1.0
    assert svc.encode_document([]) == []


def test_embedding_service_validation_and_unavailable_model() -> None:
    svc = EmbeddingService(model_name="missing/model", model_loader=lambda _n, _d: (_ for _ in ()).throw(RuntimeError("offline")))
    with pytest.raises(EmbeddingServiceError):
        svc.encode_query("test query")

    info = svc.get_info()
    assert info.loaded is False
    assert "offline" in (info.error or "")

    good = EmbeddingService(model_name="fake/model", model_loader=lambda _n, _d: _FakeModel(dim=8))
    with pytest.raises(ValueError):
        good.encode_query("   ")
    with pytest.raises(ValueError):
        good.encode_document(["valid", ""])
