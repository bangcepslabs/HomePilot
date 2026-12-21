import json
import time
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from homepilot.api.routes import persist_snapshot
from homepilot.collectors.base import CollectionMode
from homepilot.collectors.host import HostMetricsCollector
from homepilot.core.auth import hash_password, token_digest
from homepilot.core.config import Settings
from homepilot.db.models import Admin, AuthSession, HostMetric, utc_now
from homepilot.main import _cleanup_expired, create_app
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


def test_docker_api_preserves_unknown_and_stale_collector_quality(tmp_path, monkeypatch) -> None:
    class CollectorResponse:
        status = 200

        def __init__(self, payload: dict):
            self.body = json.dumps(payload).encode()

        def read(self, _limit: int) -> bytes:
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    payloads = [
        {"source": "UNAVAILABLE", "quality": "UNKNOWN", "items": []},
        {
            "source": "DOCKER_COLLECTOR",
            "quality": "STALE",
            "observed_at": "2026-12-21T00:00:00Z",
            "items": [{"container_name": "sample", "execution_state": "RUNNING"}],
        },
    ]
    monkeypatch.setattr(
        "homepilot.api.service_routes.urlopen",
        lambda *_args, **_kwargs: CollectorResponse(payloads.pop(0)),
    )
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'docker-quality.db'}",
        docker_collector_url="http://127.0.0.1:19042",
        docker_collector_token="x" * 40,
    )
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        unknown = client.get("/api/v1/docker/containers")
        stale = client.get("/api/v1/docker/containers")

    assert unknown.json()["source"] == "UNAVAILABLE"
    assert unknown.json()["quality"] == "UNKNOWN"
    assert unknown.json()["items"] == []
    assert stale.json()["source"] == "DOCKER_COLLECTOR"
    assert stale.json()["quality"] == "STALE"
    assert stale.json()["items"][0]["container_name"] == "sample"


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
        expired_range = client.get(
            "/api/v1/host/metrics/history",
            params={
                "start": (datetime.now(UTC) - timedelta(days=8)).isoformat(),
                "end": datetime.now(UTC).isoformat(),
            },
        )

    assert response.status_code == 422
    assert expired_range.status_code == 422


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


def test_expired_session_is_rejected(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'expired.db'}")
    app = create_app(settings, initialize_schema=True)

    with TestClient(app) as client:
        _create_admin(app)
        assert _login(client).status_code == 200
        token = client.cookies.get(settings.session_cookie_name)
        with app.state.session_factory.begin() as session:
            row = session.get(AuthSession, token_digest(token))
            assert row is not None
            row.expires_at = utc_now() - timedelta(seconds=1)

        assert client.get("/api/v1/system/status").status_code == 401


def test_history_enforces_configured_maximum_row_count(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'history-limit.db'}",
        history_max_rows=2,
        metrics_enabled=False,
        collection_mode=CollectionMode.MOCK,
    )
    app = create_app(settings, initialize_schema=True)
    collector = HostMetricsCollector(CollectionMode.MOCK)
    now = datetime.now(UTC)

    with TestClient(app) as client:
        for minutes_ago in (4, 3, 2, 1):
            persist_snapshot(
                app.state.session_factory,
                collector.collect_once().model_copy(
                    update={"measured_at": now - timedelta(minutes=minutes_ago)}
                ),
            )
        _create_admin(app)
        _login(client)
        response = client.get(
            "/api/v1/host/metrics/history",
            params={"start": (now - timedelta(minutes=10)).isoformat(), "end": now.isoformat()},
        )

    assert response.status_code == 200
    assert len(response.json()["points"]) == 2
    assert response.json()["truncated"] is True


def test_retention_cleanup_deletes_only_expired_metric_rows(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'retention.db'}",
        history_retention_days=7,
        metrics_enabled=False,
        collection_mode=CollectionMode.MOCK,
    )
    app = create_app(settings, initialize_schema=True)
    collector = HostMetricsCollector(CollectionMode.MOCK)
    now = datetime.now(UTC)
    with TestClient(app):
        for measured_at in (now - timedelta(days=8), now):
            persist_snapshot(
                app.state.session_factory,
                collector.collect_once().model_copy(update={"measured_at": measured_at}),
            )
        _cleanup_expired(app)

        with app.state.session_factory() as session:
            rows = list(session.scalars(select(HostMetric)))
    assert len(rows) == 1
    assert rows[0].measured_at > now - timedelta(days=7)


def test_retention_preview_is_authenticated_and_does_not_delete(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'retention-preview.db'}",
        history_retention_days=7,
        collection_mode=CollectionMode.MOCK,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        assert client.get("/api/v1/retention/preview").status_code == 401
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/retention/preview")
    assert response.status_code == 200
    assert response.json()["deletes_data"] is False
    assert response.json()["eligible_row_counts"]["raw_metrics"] == 0


def test_collection_failure_reports_unknown_and_degraded_state(tmp_path, monkeypatch) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'collector-failure.db'}",
        collection_interval_seconds=1,
        collection_mode=CollectionMode.MOCK,
    )

    def fail_collection(_self) -> None:
        raise OSError("internal path must not be returned")

    monkeypatch.setattr(HostMetricsCollector, "collect_once", fail_collection)
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and app.state.consecutive_failures == 0:
            time.sleep(0.01)
        response = client.get("/api/v1/host/metrics/current")

    body = response.json()
    assert response.status_code == 200
    assert body["freshness"] == "UNKNOWN"
    assert body["collection_state"] == "DEGRADED"
    assert body["cpu_percent"] is None
    assert "internal path" not in response.text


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
