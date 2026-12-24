from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database.database import create_database_engine, get_db, init_database
from app.database.models import User
from app.main import create_app
from app.services.auth.auth_service import (
    DEMO_REVIEWER_EMAIL,
    DEMO_REVIEWER_USERNAME,
    hash_password,
)


def _build_test_app(tmp_path: Path):
    db_file = tmp_path / "demo_auth_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_db():
        with sf() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    return engine, sf, app


def test_demo_mode_disabled_by_default(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("NIYAM_DEMO_MODE", raising=False)
    engine, _sf, app = _build_test_app(tmp_path)
    try:
        client = TestClient(app)
        status = client.get("/api/auth/status")
        assert status.status_code == 200
        assert status.json()["demo_mode"] is False
        assert status.json()["setup_required"] is True

        resp = client.post("/api/auth/demo-login")
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "demo_mode_disabled"
    finally:
        engine.dispose()


def test_demo_mode_enabled_associate_session_csrf_and_restrictions(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NIYAM_DEMO_MODE", "true")
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "5")
    engine, sf, app = _build_test_app(tmp_path)
    try:
        client = TestClient(app)
        status = client.get("/api/auth/status")
        assert status.status_code == 200
        assert status.json()["demo_mode"] is True
        # Reviewer must not be trapped on /setup when demo mode is enabled
        assert status.json()["setup_required"] is False

        # Administrator initialization must be blocked in demo mode
        setup_resp = client.post(
            "/api/auth/setup",
            json={
                "username": "admin_try",
                "email": "admin_try@example.com",
                "full_name": "Attempted Admin",
                "password": "StrongPassword123",
            },
        )
        assert setup_resp.status_code == 403
        assert setup_resp.json()["error"]["code"] == "setup_disabled_in_demo_mode"

        # Untrusted Origin rejected cleanly
        bad_origin = client.post(
            "/api/auth/demo-login",
            headers={"Origin": "https://evil.example.com"},
        )
        assert bad_origin.status_code == 403

        # Valid reviewer demo login succeeds and issues HTTP-only cookie + CSRF token
        demo_resp = client.post(
            "/api/auth/demo-login",
            headers={"Origin": "http://localhost:3000"},
        )
        assert demo_resp.status_code == 200
        payload = demo_resp.json()
        assert payload["user"]["username"] == DEMO_REVIEWER_USERNAME
        assert payload["user"]["role"] == "associate"
        assert payload["user"]["is_demo"] is True
        csrf_token = payload["csrf_token"]
        assert csrf_token
        assert "password" not in demo_resp.text.lower()

        set_cookie = demo_resp.headers.get("set-cookie", "")
        assert "niyam_session=" in set_cookie
        assert "httponly" in set_cookie.lower()

        # Idempotent second demo login reuses the exact same reviewer account and rotates the session/CSRF token
        demo_resp2 = client.post("/api/auth/demo-login")
        assert demo_resp2.status_code == 200
        assert demo_resp2.json()["user"]["id"] == payload["user"]["id"]
        rotated_csrf_token = demo_resp2.json()["csrf_token"]
        assert rotated_csrf_token != csrf_token
        with sf() as s:
            users = s.query(User).filter(User.username == DEMO_REVIEWER_USERNAME).all()
            assert len(users) == 1
            assert users[0].role == "associate"

        # Old CSRF token from rotated session must be rejected
        stale_csrf = client.post(
            "/api/threads",
            json={"title": "Blocked stale CSRF"},
            headers={"X-CSRF-Token": csrf_token},
        )
        assert stale_csrf.status_code == 403
        assert stale_csrf.json()["error"]["code"] == "csrf_validation_failed"

        # CSRF protection stays active on state-changing requests
        no_csrf = client.post("/api/threads", json={"title": "Should fail without CSRF"})
        assert no_csrf.status_code == 403
        assert no_csrf.json()["error"]["code"] == "csrf_validation_failed"

        client.headers.update({"X-CSRF-Token": rotated_csrf_token})

        # Reviewer can access normal user workspace APIs
        assert client.get("/api/threads").status_code == 200
        created = client.post("/api/threads", json={"title": "Reviewer Demo Thread"})
        assert created.status_code == 201

        # Reviewer CANNOT access Administrator-only endpoints
        assert client.get("/api/auth/users").status_code == 403
        assert (
            client.post(
                "/api/auth/users",
                json={
                    "username": "elevated",
                    "email": "elevated@example.com",
                    "full_name": "Elevated User",
                    "password": "StrongPassword123",
                    "role": "administrator",
                },
            ).status_code
            == 403
        )
        assert client.post("/api/ingestion/run", json={}).status_code == 403
        assert client.post("/api/retrieval/reindex", json={}).status_code == 403
    finally:
        engine.dispose()


def test_demo_login_fails_closed_on_unexpected_role_or_disabled(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NIYAM_DEMO_MODE", "true")
    engine, sf, app = _build_test_app(tmp_path)
    try:
        with sf() as s:
            s.add(
                User(
                    id="bad-demo-id",
                    username=DEMO_REVIEWER_USERNAME,
                    email=DEMO_REVIEWER_EMAIL,
                    full_name="Corrupted Demo",
                    role="administrator",
                    password_hash=hash_password("SomeStrongPass123"),
                    is_active=True,
                )
            )
            s.commit()

        client = TestClient(app)
        resp = client.post("/api/auth/demo-login")
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "demo_account_unavailable"

        # Change role back to associate but disable account — must still fail closed
        with sf() as s:
            u = s.get(User, "bad-demo-id")
            assert u is not None
            u.role = "associate"
            u.is_active = False
            s.commit()

        resp2 = client.post("/api/auth/demo-login")
        assert resp2.status_code == 403
        assert resp2.json()["error"]["code"] == "demo_account_unavailable"
    finally:
        engine.dispose()


def test_demo_login_rate_limiting(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("NIYAM_DEMO_MODE", "true")
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "5")
    engine, _sf, app = _build_test_app(tmp_path)
    try:
        client = TestClient(app)
        # max_demo_requests = max(10, 5*2) = 10 allowed; 11th must return 429
        for _ in range(10):
            r = client.post("/api/auth/demo-login")
            assert r.status_code == 200
        blocked = client.post("/api/auth/demo-login")
        assert blocked.status_code == 429
        assert blocked.json()["error"]["code"] == "too_many_login_attempts"
    finally:
        engine.dispose()
