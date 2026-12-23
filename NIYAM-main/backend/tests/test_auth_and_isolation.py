from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.database.database import create_database_engine, get_db, init_database
from app.database.models import Thread, UserSession
from app.main import create_app


def _setup_auth_app(tmp_path: Path, *, max_attempts: int = 5):
    db_file = tmp_path / "auth_test.db"
    engine = create_database_engine(f"sqlite:///{db_file.as_posix()}")
    init_database(engine)
    sf = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    # Seed a legacy pre-auth thread to verify first admin claims it safely
    with sf() as s:
        s.add(Thread(id="legacy-t1", title="Pre-auth legacy research"))
        s.commit()

    def override_db():
        with sf() as s:
            yield s

    app = create_app()
    app.dependency_overrides[get_db] = override_db
    return engine, sf, app


def test_first_admin_setup_login_roles_isolation_csrf_and_rate_limit(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LOGIN_MAX_ATTEMPTS", "3")
    engine, sf, app = _setup_auth_app(tmp_path)

    anon = TestClient(app)
    status_before = anon.get("/api/auth/status")
    assert status_before.status_code == 200
    assert status_before.json()["setup_required"] is True

    # Unauthenticated access to protected routes must fail cleanly with 401
    for path in ["/api/threads", "/api/matters", "/api/documents", "/api/settings/llm", "/api/usage"]:
        assert anon.get(path).status_code == 401
    assert anon.post("/api/research/ask", json={"question": "Section 43A"}).status_code == 401

    # First-run administrator setup
    admin_client = TestClient(app)
    setup_resp = admin_client.post(
        "/api/auth/setup",
        json={
            "username": "lead_admin",
            "email": "admin@niyam.in",
            "full_name": "Lead Administrator",
            "password": "AdminPassword123",
        },
    )
    assert setup_resp.status_code == 201
    admin_csrf = setup_resp.json()["csrf_token"]
    assert admin_client.get("/api/auth/status").json()["setup_required"] is False

    # Setup is disabled once an administrator exists
    second_setup = anon.post(
        "/api/auth/setup",
        json={
            "username": "attacker",
            "email": "attacker@example.com",
            "full_name": "Attacker",
            "password": "AttackerPass123",
        },
    )
    assert second_setup.status_code == 409

    # CSRF protection blocks state-changing requests missing X-CSRF-Token
    no_csrf = admin_client.post("/api/threads", json={"title": "Blocked without CSRF"})
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "csrf_validation_failed"

    # Untrusted Origin rejected cleanly
    bad_origin = admin_client.post(
        "/api/threads",
        json={"title": "Bad origin"},
        headers={"X-CSRF-Token": admin_csrf, "Origin": "https://evil.example.com"},
    )
    assert bad_origin.status_code == 403

    admin_client.headers.update({"X-CSRF-Token": admin_csrf})

    # Legacy thread is owned by first admin, NOT public
    threads_admin = admin_client.get("/api/threads").json()["items"]
    assert any(t["id"] == "legacy-t1" for t in threads_admin)

    # Admin creates two associate accounts
    a1 = admin_client.post(
        "/api/auth/users",
        json={
            "username": "assoc_one",
            "email": "a1@niyam.in",
            "full_name": "Associate One",
            "password": "AssocOnePass123",
            "role": "associate",
        },
    )
    assert a1.status_code == 201
    a1_id = a1.json()["id"]

    a2 = admin_client.post(
        "/api/auth/users",
        json={
            "username": "assoc_two",
            "email": "a2@niyam.in",
            "full_name": "Associate Two",
            "password": "AssocTwoPass123",
            "role": "associate",
        },
    )
    assert a2.status_code == 201

    # Associate 1 logs in and creates private matter + private thread
    c1 = TestClient(app)
    l1 = c1.post("/api/auth/login", json={"identifier": "assoc_one", "password": "AssocOnePass123"})
    assert l1.status_code == 200
    c1.headers.update({"X-CSRF-Token": l1.json()["csrf_token"]})

    # Role check: associate cannot list/create users or trigger global ingestion
    assert c1.get("/api/auth/users").status_code == 403
    assert c1.post("/api/ingestion/run", json={}).status_code == 403

    m1 = c1.post("/api/matters", json={"name": "Client Alpha Matter", "reference_code": "MAT-101"})
    assert m1.status_code == 201
    matter_id = m1.json()["id"]

    t1 = c1.post("/api/threads", json={"title": "Private DPDP Thread", "matter_id": matter_id})
    assert t1.status_code == 201
    thread_id = t1.json()["id"]

    # Associate 2 logs in -> cannot read legacy-t1, Associate 1's thread, or Associate 1's matter
    c2 = TestClient(app)
    l2 = c2.post("/api/auth/login", json={"identifier": "a2@niyam.in", "password": "AssocTwoPass123"})
    assert l2.status_code == 200
    c2.headers.update({"X-CSRF-Token": l2.json()["csrf_token"]})

    assert c2.get(f"/api/threads/{thread_id}").status_code == 403
    assert c2.get("/api/threads/legacy-t1").status_code == 403
    assert c2.get(f"/api/matters/{matter_id}").status_code == 403
    assert c2.get(f"/api/matters/{matter_id}/threads").status_code == 403

    # Logout invalidates session token cleanly
    assert c2.post("/api/auth/logout").status_code == 204
    assert c2.get("/api/auth/me").status_code == 401

    # Session expiry check
    with sf() as s:
        sess_row = s.query(UserSession).filter(UserSession.user_id == a1_id, UserSession.revoked_at.is_(None)).first()
        assert sess_row is not None
        sess_row.expires_at = sess_row.created_at - timedelta(minutes=5)
        s.commit()
    expired_resp = c1.get("/api/auth/me")
    assert expired_resp.status_code == 401
    assert expired_resp.json()["error"]["code"] == "session_expired"

    # Generic login errors & rate limiting (3 max attempts configured above)
    rl_client = TestClient(app)
    for _ in range(3):
        bad = rl_client.post("/api/auth/login", json={"identifier": "assoc_one", "password": "WrongPassword99"})
        assert bad.status_code == 401
        assert "does not exist" not in bad.text.lower()
    locked = rl_client.post("/api/auth/login", json={"identifier": "assoc_one", "password": "AssocOnePass123"})
    assert locked.status_code == 429

    # Admin disables associate 1
    dis = admin_client.patch(f"/api/auth/users/{a1_id}", json={"is_active": False})
    assert dis.status_code == 200
    assert dis.json()["is_active"] is False

    engine.dispose()
