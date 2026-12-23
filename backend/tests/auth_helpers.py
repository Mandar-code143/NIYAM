from __future__ import annotations

from fastapi.testclient import TestClient


def authenticate_test_client(
    client: TestClient,
    *,
    username: str = "admin_tester",
    email: str = "admin@niyam.local",
    full_name: str = "NIYAM Admin",
    password: str = "StrongPass123",
) -> str:
    """Complete first-run admin setup (or log in if already initialized) and set X-CSRF-Token header."""
    resp = client.post(
        "/api/auth/setup",
        json={
            "username": username,
            "email": email,
            "full_name": full_name,
            "password": password,
        },
    )
    if resp.status_code == 409:
        resp = client.post(
            "/api/auth/login",
            json={"identifier": username, "password": password},
        )
    assert resp.status_code in {200, 201}, f"Auth helper failed: {resp.status_code} {resp.text}"
    csrf = resp.json()["csrf_token"]
    client.headers.update({"X-CSRF-Token": csrf})
    return csrf
