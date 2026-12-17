from datetime import timedelta

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.models import Admin, HostMetric
from homepilot.main import create_app
from sqlalchemy import select


def test_health_and_readiness_are_minimal_and_readiness_uses_database(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'api.db'}")
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok"}

        ready = client.get("/ready")
        assert ready.status_code == 200
        assert ready.json() == {"status": "ready"}


def test_system_details_require_admin_session(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'api.db'}")
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        response = client.get("/api/v1/system/status")

    assert response.status_code == 401


def test_history_rejects_reversed_time_range(tmp_path) -> None:
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'api.db'}", collection_mode="MOCK"
    )
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        response = client.get(
            "/api/v1/host/metrics/history",
            params={"start": "2026-12-17T10:00:00Z", "end": "2026-12-17T09:00:00Z"},
        )

    assert response.status_code == 422


def test_login_sets_httponly_strict_cookie_and_logout_revokes_it(tmp_path) -> None:
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'auth.db'}", collection_mode="MOCK"
    )
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        _create_admin(app)
        response = _login(client)
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie
        assert "samesite=strict" in cookie
        assert "secure" not in cookie
        assert client.get("/api/v1/system/status").status_code == 200

        logout = client.post("/api/v1/auth/logout", headers={"Origin": "http://testserver"})
        assert logout.status_code == 204
        assert client.get("/api/v1/system/status").status_code == 401


def test_login_rejects_cross_origin_request(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'csrf.db'}")
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong"},
            headers={"Origin": "https://attacker.invalid"},
        )

    assert response.status_code == 403


def test_failed_logins_are_locked_and_include_retry_after(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'lockout.db'}",
        login_failure_limit=2,
        collection_mode="MOCK",
    )
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        _create_admin(app)
        for expected in (401, 429):
            response = client.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": "incorrect password"},
                headers={"Origin": "http://testserver"},
            )
            assert response.status_code == expected
        assert int(response.headers["retry-after"]) > 0
        locked = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "correct horse battery staple"},
            headers={"Origin": "http://testserver"},
        )
        assert locked.status_code == 429


def test_mock_metrics_are_available_and_persisted_in_utc(tmp_path) -> None:
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'metrics.db'}", collection_mode="MOCK"
    )
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        _wait_for_metric(app)
        current = client.get("/api/v1/host/metrics/current")
        assert current.status_code == 200
        body = current.json()
        assert body["collection_mode"] == "MOCK"
        assert body["observed_scope"] == "mock"
        assert body["quality"] == "MOCK"
        assert body["measured_at_utc"].endswith("Z")

        with app.state.session_factory() as session:
            row = session.scalar(select(HostMetric))
        assert row is not None
        assert row.measured_at.utcoffset() == timedelta(0)


def _create_admin(app) -> None:
    with app.state.session_factory.begin() as session:
        session.add(
            Admin(username="admin", password_hash=hash_password("correct horse battery staple"))
        )


def _login(client: TestClient):
    return client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "correct horse battery staple"},
        headers={"Origin": "http://testserver"},
    )


def _wait_for_metric(app) -> None:
    import time

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with app.state.session_factory() as session:
            if session.scalar(select(HostMetric)) is not None:
                return
        time.sleep(0.01)
    raise AssertionError("collector did not persist its initial mock snapshot")
