from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.routes import evaluation as eval_route_mod
from app.config import APP_VERSION, PROJECT_ROOT
from app.database.database import create_database_engine, get_db, init_database
from app.database.models import Chunk, Document, LegalStatus, Section
from app.main import create_app
from app.services.evaluation import evaluation_store
from app.services.evaluation.evaluator import resolve_eval_fixture_path
from app.services.ingestion.source_registry import SUPPORTING_SOURCES
from tests.auth_helpers import authenticate_test_client


def test_eval_fixture_resolver_unifies_api_and_runner_with_spaces(tmp_path: Path, monkeypatch) -> None:
    spaced_dir = tmp_path / "custom eval path with spaces"
    spaced_dir.mkdir(parents=True, exist_ok=True)
    custom_fixture = spaced_dir / "custom_eval.json"
    reports_dir = tmp_path / "eval_reports"
    db_file = tmp_path / "eval_spaces.db"

    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with sf() as s:
        s.add(
            Document(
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
        )
        s.add(
            Section(
                id="IT_ACT_2000_S43A",
                document_id="IT_ACT_2000",
                provision_type="section",
                provision_number="43A",
                heading="Compensation for failure to protect data",
                full_text="Body corporate handling sensitive personal data...",
                hierarchy_path="CHAPTER IX / SECTION 43A",
                page_start=21,
                page_end=22,
                parse_status="parsed",
                parse_confidence=0.95,
                text_hash="a" * 64,
            )
        )
        s.add(
            Chunk(
                id="IT_ACT_2000_S43A_C01",
                document_id="IT_ACT_2000",
                section_id="IT_ACT_2000_S43A",
                chunk_index=1,
                text="Body corporate handling sensitive personal data...",
                page_start=21,
                page_end=22,
                text_hash="a" * 64,
            )
        )
        s.commit()

    custom_fixture.write_text(
        json.dumps(
            {
                "dataset_id": "custom_spaced_ds",
                "dataset_version": "2.0-test",
                "total_questions": 1,
                "cases": [
                    {
                        "id": "SP-001",
                        "category": "exact_identifier",
                        "difficulty": "easy",
                        "question": "What does Section 43A cover?",
                        "expected_answerable": True,
                        "expected_refusal_reason": None,
                        "expected_primary_section_ids": ["IT_ACT_2000_S43A"],
                        "accepted_secondary_section_ids": [],
                        "expected_closest_section_ids": [],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("EVAL_FIXTURE_PATH", str(custom_fixture))
    monkeypatch.setattr(eval_route_mod, "DEFAULT_EVAL_FIXTURE", None)
    monkeypatch.setattr(
        eval_route_mod,
        "EvaluationStore",
        lambda: evaluation_store.EvaluationStore(reports_dir=reports_dir),
    )

    assert resolve_eval_fixture_path() == custom_fixture

    captured_paths: list[Path | None] = []
    orig_exec = eval_route_mod.evaluation_coordinator.execute_and_persist

    def _spy_exec(**kwargs):
        captured_paths.append(kwargs.get("fixture_path"))
        kwargs["reports_dir"] = reports_dir
        kwargs["enable_semantic"] = False
        return orig_exec(**kwargs)

    monkeypatch.setattr(eval_route_mod.evaluation_coordinator, "execute_and_persist", _spy_exec)

    app = create_app()

    def override_db():
        with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    authenticate_test_client(client)

    ds_resp = client.get("/api/evaluation/dataset")
    assert ds_resp.status_code == 200
    assert ds_resp.json()["dataset_id"] == "custom_spaced_ds"

    run_resp = client.post("/api/evaluation/run", json={"mode": "retrieval_only"})
    assert run_resp.status_code == 200
    assert run_resp.json()["dataset_id"] == "custom_spaced_ds"
    assert captured_paths == [custom_fixture]
    engine.dispose()


def test_legal_status_endpoint_returns_unverified_in_force_and_not_yet_in_force(tmp_path: Path) -> None:
    db_file = tmp_path / "legal_status_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    with sf() as s:
        s.add(
            Document(
                id="DPDP_ACT_2023",
                title="Digital Personal Data Protection Act, 2023",
                short_title="DPDP Act, 2023",
                document_type="act",
                jurisdiction="India",
                year=2023,
                issuing_authority="MeitY",
                official_url="https://www.meity.gov.in/",
                ingestion_status="completed",
                extraction_status="completed",
                page_count=21,
            )
        )
        for sec_id, num in (("S_UNVER", "1"), ("S_INFORCE", "18"), ("S_FUTURE", "3")):
            s.add(
                Section(
                    id=sec_id,
                    document_id="DPDP_ACT_2023",
                    provision_type="section",
                    provision_number=num,
                    heading=f"Section {num}",
                    full_text="Provision text",
                    hierarchy_path=f"SECTION {num}",
                    page_start=1,
                    page_end=1,
                    parse_status="parsed",
                    parse_confidence=0.95,
                    text_hash="b" * 64,
                )
            )
        s.add(
            LegalStatus(
                id="LS_S18",
                provision_id="S_INFORCE",
                effective_from=date(2025, 11, 13),
                status="in_force",
                notification_source_id="DPDP_COMMENCEMENT_GSR_843E",
                verified_at=datetime(2025, 11, 13, tzinfo=timezone.utc),
            )
        )
        s.add(
            LegalStatus(
                id="LS_S3",
                provision_id="S_FUTURE",
                effective_from=date(2027, 5, 13),
                status="not_yet_in_force",
                notification_source_id="DPDP_COMMENCEMENT_GSR_843E",
                verified_at=datetime(2025, 11, 13, tzinfo=timezone.utc),
            )
        )
        s.commit()

    app = create_app()

    def override_db():
        with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    authenticate_test_client(client)

    r_unver = client.get("/api/sections/S_UNVER").json()
    assert r_unver["legal_status"]["status"] == "unverified"
    assert r_unver["legal_status"]["effective_from"] is None

    r_inforce = client.get("/api/sections/S_INFORCE").json()
    assert r_inforce["legal_status"]["status"] == "in_force"
    assert r_inforce["legal_status"]["effective_from"] == "2025-11-13"
    assert r_inforce["legal_status"]["notification_source_id"] == "DPDP_COMMENCEMENT_GSR_843E"

    r_future = client.get("/api/sections/S_FUTURE").json()
    assert r_future["legal_status"]["status"] == "not_yet_in_force"
    assert r_future["legal_status"]["effective_from"] == "2027-05-13"
    engine.dispose()


def test_supporting_sources_are_honestly_marked_unverified() -> None:
    ids = {s.supporting_id for s in SUPPORTING_SOURCES}
    assert "DPDP_RULES_CORRIGENDUM_GSR_892E" in ids
    assert "IT_ACT_AMENDMENTS_PENDING_VERIFICATION" in ids
    assert "IT_INTERMEDIARY_CORRIGENDUM_GSR_148E_2026" not in ids
    for src in SUPPORTING_SOURCES:
        assert src.verification_status == "metadata_only_unverified"


def test_bootstrap_cli_exits_nonzero_when_degraded_unless_allowed(tmp_path: Path) -> None:
    empty_root = tmp_path / "empty_niyam"
    empty_root.mkdir()
    (empty_root / ".env.example").write_text("GEMINI_API_KEY=\n", encoding="utf-8")

    proc_strict = subprocess.run(
        [
            sys.executable,
            str(PROJECT_ROOT / "scripts" / "bootstrap_install.py"),
            "--project-root",
            str(empty_root),
            "--skip-download",
            "--skip-vector-index",
            "--skip-eval-dataset",
            "--check-only",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_strict.returncode == 1


def test_constraints_lockfile_and_script_hardening_and_readme_consistency() -> None:
    constraints_file = PROJECT_ROOT / "backend" / "constraints.tested-py310.txt"
    assert constraints_file.is_file()
    pinned_lines = [
        line for line in constraints_file.read_text(encoding="utf-8").splitlines() if "==" in line
    ]
    assert len(pinned_lines) >= 100

    install_ps1 = (PROJECT_ROOT / "install.ps1").read_text(encoding="utf-8")
    assert "-c backend\\constraints.tested-py310.txt" in install_ps1
    assert "exit $BootstrapExit" in install_ps1

    start_ps1 = (PROJECT_ROOT / "start.ps1").read_text(encoding="utf-8")
    assert "Stop-OwnedProcess" in start_ps1
    assert "exit 1" in start_ps1

    stop_ps1 = (PROJECT_ROOT / "stop.ps1").read_text(encoding="utf-8")
    assert "AllowedNames" in stop_ps1

    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    assert "docs/SECURITY.md" not in readme
    assert "docs/DAY5_DEPLOYMENT_GUIDE.md" not in readme
    assert f"v{APP_VERSION}" in readme
