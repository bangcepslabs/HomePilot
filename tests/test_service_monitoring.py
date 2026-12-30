import asyncio
import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.models import (
    Admin,
    HealthCheckHistory,
    Service,
    ServiceEvent,
    ServiceObservation,
)
from homepilot.main import create_app
from homepilot.services import docker_collector
from homepilot.services.adapters import (
    AdapterObservation,
    parse_docker_container,
    parse_docker_stats,
)
from homepilot.services.engine import _health_transition, detect_stale_services, persist_observation
from homepilot.services.healthcheck import HealthTargetError, check_http, validate_health_target
from sqlalchemy import select


def test_health_targets_require_exact_allowlist_and_reject_metadata() -> None:
    assert validate_health_target("http://127.0.0.1:8093/health", ["127.0.0.1:8093"]) == (
        "127.0.0.1",
        8093,
    )
    for url, allowed in [
        ("ftp://example.test:80/", ["example.test:80"]),
        ("http://user:secret@example.test/", ["example.test:80"]),
        ("http://example.test/", []),
        ("http://169.254.169.254/latest/meta-data", ["169.254.169.254:80"]),
        ("http://example.test/health?token=secret", ["example.test:80"]),
    ]:
        with pytest.raises(HealthTargetError):
            validate_health_target(url, allowed)


def test_docker_projection_omits_sensitive_inspect_fields_and_unknown_health() -> None:
    data = parse_docker_container(
        {
            "Id": "abcdef",
            "Names": ["/private"],
            "Config": {"Image": "sample:1", "Env": ["TOKEN=secret"]},
            "State": {"Status": "running", "Health": None, "StartedAt": "2026-12-18T00:00:00Z"},
            "HostConfig": {"Memory": 512},
            "RestartCount": 2,
        }
    )
    assert data["execution_state"] == "RUNNING"
    assert data["health_state"] == "UNKNOWN"
    assert data["restart_count"] == 2
    assert "Env" not in data and "TOKEN=secret" not in json.dumps(data, default=str)


def test_stopped_docker_projection_preserves_state_without_requesting_stats(monkeypatch) -> None:
    container_id = "a" * 64
    calls: list[str] = []

    def fake_docker_get(path: str) -> dict:
        calls.append(path)
        assert path == f"/containers/{container_id}/json"
        return {
            "Id": container_id,
            "Name": "/stopped-test",
            "Created": "2026-12-21T00:00:00Z",
            "State": {
                "Status": "exited",
                "StartedAt": "2026-12-21T00:00:00Z",
                "FinishedAt": "2026-12-21T00:01:00Z",
            },
            "Config": {"Image": "alpine:test", "Labels": {}},
            "HostConfig": {"Memory": 0},
            "RestartCount": 0,
        }

    monkeypatch.setattr(docker_collector, "docker_get", fake_docker_get)
    projection = docker_collector.safe_projection({"Id": container_id})

    assert projection["execution_state"] == "STOPPED"
    assert projection["metrics_state"] == "NOT_RUNNING"
    assert projection["cpu_percent"] is None
    assert projection["memory_usage_bytes"] is None
    assert calls == [f"/containers/{container_id}/json"]


def test_docker_cpu_and_usage_metrics_are_calculated_from_deltas() -> None:
    stats = {
        "cpu_stats": {
            "system_cpu_usage": 1000,
            "online_cpus": 4,
            "cpu_usage": {"total_usage": 300, "percpu_usage": [1, 2, 3, 4]},
        },
        "precpu_stats": {
            "cpu_usage": {"total_usage": 100, "percpu_usage": [1, 2, 3, 4]},
            "system_cpu_usage": 900,
        },
        "memory_stats": {"usage": 100, "limit": 200},
        "networks": {"eth0": {"rx_bytes": 10, "tx_bytes": 20}},
        "blkio_stats": {
            "io_service_bytes_recursive": [
                {"op": "Read", "value": 30},
                {"op": "Write", "value": 40},
            ]
        },
    }
    result = parse_docker_stats(stats)
    assert result["cpu_percent"] == 800.0
    assert result["memory_usage_bytes"] == 100
    assert result["network_rx_bytes"] == 10
    assert result["block_write_bytes"] == 40


def test_thresholds_require_three_failures_and_two_successes() -> None:
    service = SimpleNamespace(failure_threshold=3, recovery_threshold=2)
    state, success, failure = "UNKNOWN", 0, 0
    failed = AdapterObservation(source="HTTP", error_type="connection_error", success=False)
    for expected in ("DEGRADED", "DEGRADED", "OFFLINE"):
        state, success, failure = _health_transition(state, failed, service, success, failure)
        assert state == expected
    ok = AdapterObservation(source="HTTP", success=True)
    state, success, failure = _health_transition(state, ok, service, success, failure)
    assert state == "OFFLINE"
    state, success, failure = _health_transition(state, ok, service, success, failure)
    assert state == "HEALTHY"


def test_http_probe_does_not_follow_redirects_or_store_body() -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/")
            self.end_headers()
            self.wfile.write(b"private response data")

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        port = server.server_address[1]
        service = SimpleNamespace(target_url=f"http://127.0.0.1:{port}/health", timeout_seconds=2)
        result = asyncio.run(check_http(service, [f"127.0.0.1:{port}"]))
        assert result.http_status == 302
        assert result.error_type == "redirect_disabled"
        assert result.success is False
        assert "private response" not in repr(result)
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_service_registry_auth_csrf_duplicate_and_deactivation(tmp_path) -> None:
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'registry.db'}", collection_mode="MOCK"
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        with app.state.session_factory.begin() as session:
            session.add(
                Admin(username="admin", password_hash=hash_password("correct horse battery staple"))
            )
        assert client.get("/api/v1/services").status_code == 401
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"username": "admin", "password": "correct horse battery staple"},
                headers={"origin": "http://testserver"},
            ).status_code
            == 200
        )
        payload = {
            "id": "sample",
            "name": "Sample",
            "service_type": "CUSTOM",
            "adapter_type": "MOCK",
        }
        assert client.post("/api/v1/services", json=payload).status_code == 403
        headers = {"origin": "http://testserver"}
        created = client.post("/api/v1/services", json=payload, headers=headers)
        assert created.status_code == 201
        assert created.json()["health_state"] == "UNKNOWN"
        assert client.post("/api/v1/services", json=payload, headers=headers).status_code == 409
        changed = client.patch("/api/v1/services/sample", json={"enabled": False}, headers=headers)
        assert changed.status_code == 200 and changed.json()["enabled"] is False
        assert client.get("/api/v1/characters/states").json()[0]["state"] == "OFFLINE"


def test_service_dependencies_require_admin_csrf_and_reject_cycles(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'dependencies.db'}",
        collection_mode="MOCK",
    )
    app = create_app(settings, initialize_schema=True)
    headers = {"origin": "http://testserver"}
    with TestClient(app) as client:
        with app.state.session_factory.begin() as session:
            session.add(
                Admin(username="admin", password_hash=hash_password("correct horse battery staple"))
            )
        assert client.get("/api/v1/services/dependency-graph").status_code == 401
        client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "correct horse battery staple"},
            headers=headers,
        )
        for service_id in ("web", "db", "cache"):
            response = client.post(
                "/api/v1/services",
                json={
                    "id": service_id,
                    "name": service_id,
                    "service_type": "CUSTOM",
                    "adapter_type": "MOCK",
                },
                headers=headers,
            )
            assert response.status_code == 201
        assert client.get("/api/v1/services/web/dependencies").status_code == 200
        assert client.get("/api/v1/services/dependency-graph").status_code == 200
        assert client.get("/api/v1/services/dependency-graph").json()["total"] == 3
        assert (
            client.put("/api/v1/services/web/dependencies", json={"requires": ["db"]}).status_code
            == 403
        )
        saved = client.put(
            "/api/v1/services/web/dependencies", json={"requires": ["db"]}, headers=headers
        )
        assert saved.status_code == 200
        assert [item["id"] for item in saved.json()["requires"]] == ["db"]
        assert saved.json()["dependencies_ready"] is False
        assert saved.json()["blockers"] == [{"id": "db", "reason": "unobserved"}]
        graph = client.get("/api/v1/services/dependency-graph").json()
        assert "target_url" not in graph and "credentials" not in graph
        assert graph["cycle_detected"] is False
        assert graph["truncated"] is False
        assert {node["id"]: node["layer"] for node in graph["nodes"]}["db"] < {
            node["id"]: node["layer"] for node in graph["nodes"]
        }["web"]
        assert graph["edges"] == [{"prerequisite_id": "db", "dependent_id": "web"}]
        assert (
            client.put(
                "/api/v1/services/db/dependencies", json={"requires": ["web"]}, headers=headers
            ).status_code
            == 422
        )
        assert (
            client.put(
                "/api/v1/services/web/dependencies", json={"requires": ["web"]}, headers=headers
            ).status_code
            == 422
        )
        assert (
            client.put(
                "/api/v1/services/web/dependencies", json={"requires": ["missing"]}, headers=headers
            ).status_code
            == 422
        )
        assert (
            client.put(
                "/api/v1/services/web/dependencies",
                json={"requires": ["db", "db"]},
                headers=headers,
            ).status_code
            == 422
        )

        now = datetime.now(UTC)
        with app.state.session_factory.begin() as session:
            session.add(
                ServiceObservation(
                    service_id="db",
                    observed_at=now,
                    health_state="HEALTHY",
                    quality="OBSERVED",
                    source="HTTP",
                )
            )
        ready = client.get("/api/v1/services/web/dependencies").json()
        assert ready["dependencies_ready"] is True
        assert ready["blockers"] == []


def test_observation_events_are_transition_based(tmp_path) -> None:
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'events.db'}", collection_mode="MOCK"
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app):
        with app.state.session_factory.begin() as session:
            session.add(
                Service(
                    id="x",
                    name="X",
                    service_type="HTTP",
                    adapter_type="HTTP",
                    target_url="http://127.0.0.1:80/",
                    host_id="local",
                    registered_at=datetime.now(UTC),
                    modified_at=datetime.now(UTC),
                )
            )
        for _ in range(3):
            persist_observation(
                app.state.session_factory,
                "x",
                AdapterObservation(source="HTTP", error_type="connection_error", success=False),
            )
        with app.state.session_factory() as session:
            events = list(
                session.scalars(select(ServiceEvent).where(ServiceEvent.service_id == "x"))
            )
            history = list(
                session.scalars(
                    select(HealthCheckHistory).where(HealthCheckHistory.service_id == "x")
                )
            )
    event_types = [event.event_type for event in events]
    assert event_types.count("HEALTH_CHECK_FAILED") == 1
    assert event_types.count("SERVICE_OFFLINE") == 1
    assert [item.consecutive_failures for item in history] == [1, 2, 3]


def test_stale_event_is_emitted_once_and_recovery_is_recorded(tmp_path) -> None:
    settings = Settings(
        _env_file=None, database_url=f"sqlite:///{tmp_path / 'stale.db'}", collection_mode="MOCK"
    )
    app = create_app(settings, initialize_schema=True)
    old_time = datetime.now(UTC) - timedelta(minutes=10)
    with TestClient(app):
        with app.state.session_factory.begin() as session:
            service = Service(
                id="stale",
                name="Stale",
                service_type="HTTP",
                adapter_type="HTTP",
                target_url="http://127.0.0.1:80/",
                host_id="local",
                registered_at=old_time,
                modified_at=old_time,
                check_interval_seconds=30,
            )
            session.add(service)
            session.add(
                ServiceObservation(
                    service_id="stale",
                    observed_at=old_time,
                    execution_state="UNKNOWN",
                    health_state="HEALTHY",
                    task_state="UNKNOWN",
                    source="HTTP",
                    quality="OBSERVED",
                )
            )
        assert detect_stale_services(app.state.session_factory) == 1
        assert detect_stale_services(app.state.session_factory) == 0
        persist_observation(
            app.state.session_factory,
            "stale",
            AdapterObservation(source="HTTP", health_state="HEALTHY", success=True),
        )
        with app.state.session_factory() as session:
            events = list(
                session.scalars(select(ServiceEvent).where(ServiceEvent.service_id == "stale"))
            )
        assert [event.event_type for event in events].count("DATA_STALE") == 1
        assert [event.event_type for event in events].count("SERVICE_RECOVERED") == 1


def test_service_api_projects_stale_and_disabled_health_consistently(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'service-projection.db'}",
        collection_mode="MOCK",
    )
    app = create_app(settings, initialize_schema=True)
    old_time = datetime.now(UTC) - timedelta(minutes=10)
    with TestClient(app) as client:
        with app.state.session_factory.begin() as session:
            session.add(
                Admin(username="admin", password_hash=hash_password("correct horse battery staple"))
            )
            for service_id, enabled in (("stale", True), ("disabled", False)):
                session.add(
                    Service(
                        id=service_id,
                        name=service_id.title(),
                        service_type="CUSTOM",
                        adapter_type="MOCK",
                        host_id="local",
                        enabled=enabled,
                        registered_at=old_time,
                        modified_at=old_time,
                        check_interval_seconds=30,
                    )
                )
                session.add(
                    ServiceObservation(
                        service_id=service_id,
                        observed_at=old_time,
                        execution_state="UNKNOWN",
                        health_state="HEALTHY",
                        task_state="UNKNOWN",
                        source="MOCK",
                        quality="OBSERVED",
                    )
                )

        login = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "correct horse battery staple"},
            headers={"origin": "http://testserver"},
        )
        assert login.status_code == 200

        items = {item["id"]: item for item in client.get("/api/v1/services").json()["items"]}
        assert items["stale"]["health_state"] == "STALE"
        assert items["disabled"]["health_state"] == "UNKNOWN"
        assert client.get("/api/v1/services/stale").json()["health_state"] == "STALE"
        assert client.get("/api/v1/services/stale/health").json()["health_state"] == "STALE"
        summary = client.get("/api/v1/services/summary").json()["health"]
        assert summary["STALE"] == 1
        assert summary["UNKNOWN"] == 1


def test_service_history_cleanup_respects_retention_and_caps_observations(tmp_path) -> None:
    from homepilot.db.models import utc_now
    from homepilot.services.engine import cleanup_service_history

    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'retention.db'}",
        collection_mode="MOCK",
        service_history_retention_days=2,
        event_retention_days=3,
    )
    app = create_app(settings, initialize_schema=True)
    old_time = utc_now() - timedelta(days=5)
    with TestClient(app):
        with app.state.session_factory.begin() as session:
            session.add(
                Service(
                    id="retention",
                    name="Retention",
                    service_type="CUSTOM",
                    adapter_type="MOCK",
                    host_id="local",
                    registered_at=old_time,
                    modified_at=old_time,
                )
            )
            session.flush()
            session.add(
                HealthCheckHistory(
                    service_id="retention",
                    checked_at=old_time,
                    result="UNHEALTHY",
                    consecutive_successes=0,
                    consecutive_failures=3,
                )
            )
            session.add(
                ServiceEvent(
                    service_id="retention",
                    event_type="HEALTH_CHANGED",
                    occurred_at=old_time,
                    source="TEST",
                )
            )
            session.add(
                ServiceObservation(
                    service_id="retention",
                    observed_at=old_time,
                    execution_state="UNKNOWN",
                    health_state="UNKNOWN",
                    task_state="UNKNOWN",
                    source="MOCK",
                    quality="MOCK",
                )
            )
        cleanup_service_history(app.state.session_factory, settings)
        with app.state.session_factory() as session:
            assert session.scalar(select(HealthCheckHistory.id)) is None
            assert session.scalar(select(ServiceEvent.id)) is None
            assert session.scalar(select(ServiceObservation.id)) is not None


def test_service_cleanup_preserves_latest_observation_and_batches_old_rows(tmp_path) -> None:
    from homepilot.db.models import utc_now
    from homepilot.services.engine import cleanup_service_history

    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'retention-batch.db'}",
        collection_mode="MOCK",
        service_history_retention_days=7,
        event_retention_days=365,
    )
    app = create_app(settings, initialize_schema=True)
    now = utc_now()
    with TestClient(app):
        with app.state.session_factory.begin() as session:
            session.add(
                Service(
                    id="retention-batch",
                    name="Retention batch",
                    service_type="CUSTOM",
                    adapter_type="MOCK",
                    host_id="local",
                )
            )
            session.flush()
            for offset in range(1002):
                session.add(
                    ServiceObservation(
                        service_id="retention-batch",
                        observed_at=now - timedelta(days=10, seconds=offset),
                        execution_state="RUNNING",
                        health_state="HEALTHY",
                        task_state="IDLE",
                        source="MOCK",
                        quality="MOCK",
                    )
                )
            session.add(
                ServiceObservation(
                    service_id="retention-batch",
                    observed_at=now,
                    execution_state="RUNNING",
                    health_state="HEALTHY",
                    task_state="IDLE",
                    source="MOCK",
                    quality="MOCK",
                )
            )
        cleanup_service_history(app.state.session_factory, settings)
        with app.state.session_factory() as session:
            rows = list(
                session.scalars(
                    select(ServiceObservation).where(
                        ServiceObservation.service_id == "retention-batch"
                    )
                )
            )
    assert len(rows) == 1
    assert rows[0].observed_at == now
