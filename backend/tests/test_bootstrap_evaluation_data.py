from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

from app.api.routes import evaluation as eval_route_mod
from app.database.database import create_database_engine, get_db, init_database
from app.main import create_app
from app.services.evaluation.evaluator import load_evaluation_fixture
from scripts import bootstrap_evaluation_data as bed
from tests.auth_helpers import authenticate_test_client


def _make_synthetic_40_bytes() -> bytes:
    """Create synthetic test-only 40-case JSON matching required schema (NOT real CEHPOINT questions)."""
    categories = [
        ("exact_identifier", 8, True, None),
        ("conceptual_paraphrase", 10, True, None),
        ("cross_instrument", 8, True, None),
        ("definitions_and_schedules", 6, True, None),
        ("ambiguous_provision", 4, False, "ambiguous_provision"),
        ("out_of_scope_or_unanswerable", 4, False, "out_of_scope"),
    ]
    cases = []
    idx = 1
    for cat, count, answerable, refusal_reason in categories:
        for _ in range(count):
            cases.append(
                {
                    "id": f"SYN-{idx:03d}",
                    "category": cat,
                    "difficulty": "easy",
                    "question": f"Synthetic test question #{idx} for schema validation?",
                    "expected_answerable": answerable,
                    "expected_refusal_reason": refusal_reason,
                    "expected_primary_section_ids": ["IT_ACT_2000_S43A"] if answerable else [],
                    "accepted_secondary_section_ids": [],
                    "expected_closest_section_ids": [],
                    "source_pages": [],
                }
            )
            idx += 1
    payload = {
        "dataset_id": "synthetic_test_only",
        "dataset_version": "0.1-test",
        "total_questions": 40,
        "cases": cases,
    }
    return json.dumps(payload).encode("utf-8")


def test_validate_dataset_bytes_schema_and_hash_checks() -> None:
    raw = _make_synthetic_40_bytes()
    expected_sha = bed.sha256_bytes(raw)

    payload, actual_sha = bed.validate_dataset_bytes(raw, expected_sha256=expected_sha)
    assert actual_sha == expected_sha
    assert payload["total_questions"] == 40

    # Hash mismatch rejected
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        bed.validate_dataset_bytes(raw, expected_sha256="0" * 64)

    # Empty / corrupt JSON rejected
    with pytest.raises(ValueError, match="empty"):
        bed.validate_dataset_bytes(b"", expected_sha256=None)
    with pytest.raises(ValueError, match="valid UTF-8 JSON"):
        bed.validate_dataset_bytes(b"{not-json", expected_sha256=None)

    # Wrong case count rejected
    with pytest.raises(ValueError, match="Expected exactly 40 cases"):
        bed.validate_dataset_bytes(json.dumps({"total_questions": 1, "cases": []}).encode("utf-8"), expected_sha256=None)


def test_host_allowlist_and_https_enforcement() -> None:
    assert bed._validate_public_https_host(bed.EVAL_DATASET_URL) == "raw.githubusercontent.com"
    with pytest.raises(ValueError, match="HTTPS"):
        bed._validate_public_https_host("http://raw.githubusercontent.com/test.json")
    with pytest.raises(ValueError, match="Refusing evaluation dataset host"):
        bed._validate_public_https_host("https://evil.example.com/test.json")
    with pytest.raises(ValueError, match="Refusing evaluation dataset host"):
        bed._validate_public_https_host("https://127.0.0.1/test.json")


def test_bootstrap_download_atomic_idempotent_and_corrupt_handling(tmp_path: Path, monkeypatch) -> None:
    raw = _make_synthetic_40_bytes()
    sha = bed.sha256_bytes(raw)
    target = tmp_path / "storage" / "evaluation" / "day3_legal_evaluation_40.json"

    # Missing file without download -> missing status + recovery hint
    res_missing = bed.bootstrap_evaluation_dataset(
        target_path=target,
        expected_sha256=sha,
        allow_download=False,
    )
    assert res_missing.status == "missing"
    assert res_missing.recovery

    # Mock download success -> downloaded atomically
    monkeypatch.setattr(bed, "_download_dataset_bytes", lambda _url: raw)
    res_dl = bed.bootstrap_evaluation_dataset(
        target_path=target,
        expected_sha256=sha,
        allow_download=True,
    )
    assert res_dl.status == "downloaded"
    assert target.is_file()
    assert res_dl.total_cases == 40
    assert res_dl.actual_sha256 == sha

    # Second run reuses existing valid file without downloading again
    def _should_not_call(_url):
        raise AssertionError("Should not re-download when existing file matches SHA-256")

    monkeypatch.setattr(bed, "_download_dataset_bytes", _should_not_call)
    res_reuse = bed.bootstrap_evaluation_dataset(
        target_path=target,
        expected_sha256=sha,
        allow_download=True,
    )
    assert res_reuse.status == "present_valid"

    # Corrupt file with check_only -> invalid status
    target.write_text("{corrupted", encoding="utf-8")
    res_bad = bed.bootstrap_evaluation_dataset(
        target_path=target,
        expected_sha256=sha,
        check_only=True,
    )
    assert res_bad.status == "invalid"

    # Download with wrong checksum must fail and leave no temp file behind
    monkeypatch.setattr(bed, "_download_dataset_bytes", lambda _url: b'{"bad": true}')
    fresh_target = tmp_path / "storage" / "evaluation" / "fresh.json"
    res_hash_fail = bed.bootstrap_evaluation_dataset(
        target_path=fresh_target,
        expected_sha256=sha,
        allow_download=True,
    )
    assert res_hash_fail.status == "failed"
    assert not fresh_target.exists()


def test_evaluation_api_handles_missing_and_corrupt_dataset_cleanly(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "eval_missing.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    missing_fixture = tmp_path / "does_not_exist.json"
    monkeypatch.setattr(eval_route_mod, "DEFAULT_EVAL_FIXTURE", missing_fixture)

    with pytest.raises(FileNotFoundError, match="bootstrap_evaluation_data.py"):
        load_evaluation_fixture(missing_fixture)

    def override_db():
        with sf() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    authenticate_test_client(client)

    r_missing = client.get("/api/evaluation/dataset")
    assert r_missing.status_code == 404
    assert r_missing.json()["error"]["code"] == "evaluation_dataset_unavailable"
    assert "bootstrap_evaluation_data.py" in r_missing.json()["error"]["message"]

    # Corrupt JSON -> clean 422 structured error
    corrupt_fixture = tmp_path / "corrupt.json"
    corrupt_fixture.write_text("{broken json", encoding="utf-8")
    monkeypatch.setattr(eval_route_mod, "DEFAULT_EVAL_FIXTURE", corrupt_fixture)
    r_corrupt = client.get("/api/evaluation/dataset")
    assert r_corrupt.status_code == 422
    assert r_corrupt.json()["error"]["code"] == "invalid_evaluation_dataset"
    engine.dispose()
