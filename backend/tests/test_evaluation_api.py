from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database.database import create_database_engine, get_db, init_database
from app.main import create_app
from app.services.evaluation import evaluation_store
from app.services.evaluation.evaluation_runner import evaluation_coordinator
from tests.auth_helpers import authenticate_test_client
from tests.test_evaluation_runner import _seed_eval_fixture_and_db


def test_evaluation_api_routes_validation_and_exports(tmp_path: Path, monkeypatch) -> None:
    sf, fixture_path, cfg = _seed_eval_fixture_and_db(tmp_path)
    reports_dir = tmp_path / "api_eval_reports"

    # Point EvaluationStore default dir & evaluator fixture cleanly to tmp_path so real reports are untouched
    from app.api.routes import evaluation as eval_route_mod
    from app.services.evaluation import evaluation_runner as runner_mod

    monkeypatch.setattr(eval_route_mod, "DEFAULT_EVAL_FIXTURE", fixture_path)
    monkeypatch.setattr(eval_route_mod, "EvaluationStore", lambda: evaluation_store.EvaluationStore(reports_dir=reports_dir))

    orig_exec = runner_mod.evaluation_coordinator.execute_and_persist

    def _patched_exec(**kwargs):
        kwargs["fixture_path"] = fixture_path
        kwargs["reports_dir"] = reports_dir
        kwargs["enable_semantic"] = False
        kwargs["settings"] = cfg
        return orig_exec(**kwargs)

    monkeypatch.setattr(eval_route_mod.evaluation_coordinator, "execute_and_persist", _patched_exec)

    app = create_app()

    def override_db():
        with sf() as s:
            yield s

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)
    authenticate_test_client(client)

    # 1. Dataset inspection
    r_ds = client.get("/api/evaluation/dataset")
    assert r_ds.status_code == 200
    assert r_ds.json()["total_questions"] == 3

    # 2. Invalid selected case ID rejected cleanly
    r_bad_case = client.post(
        "/api/evaluation/run",
        json={"mode": "selected_cases", "case_ids": ["UNKNOWN-999"]},
    )
    assert r_bad_case.status_code == 400

    # 3. Run retrieval-only evaluation
    r_run = client.post("/api/evaluation/run", json={"mode": "retrieval_only"})
    assert r_run.status_code == 200
    run_data = r_run.json()
    run_id = run_data["run_id"]
    assert run_data["status"] == "completed"
    assert run_data["passed_cases"] == 3

    # 4. List & get run detail
    r_list = client.get("/api/evaluation/runs")
    assert r_list.status_code == 200
    assert r_list.json()["runs"][0]["run_id"] == run_id

    r_get = client.get(f"/api/evaluation/runs/{run_id}")
    assert r_get.status_code == 200
    assert r_get.json()["run_id"] == run_id

    # 5. Path traversal / bad run_id & unknown run_id checks
    assert client.get("/api/evaluation/runs/..%2Fsecret").status_code in {400, 404}
    assert client.get("/api/evaluation/runs/nonexistent_run_123").status_code == 404

    # 6. CSV & JSON exports
    r_csv = client.get(f"/api/evaluation/runs/{run_id}/export?format=csv")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    assert "T-001" in r_csv.text

    r_json = client.get(f"/api/evaluation/runs/{run_id}/export?format=json")
    assert r_json.status_code == 200
    assert run_id in r_json.text
