import json
import time
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from homepilot.api.routes import persist_snapshot
from homepilot.collectors.base import CollectionMode
from homepilot.collectors.host import HostMetricsCollector
from homepilot.core.auth import hash_password, token_digest
from homepilot.core.config import Settings
from homepilot.db.models import (
    Admin,
    AIAnalysisJob,
    AuthSession,
    HostMetric,
    Incident,
    Notification,
    NotificationChannel,
    NotificationDelivery,
    utc_now,
)
from homepilot.main import _cleanup_expired, create_app
from homepilot.services.worker_monitor import persist_worker_health_sample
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


def test_system_status_reports_background_loop_liveness_without_claiming_integration_readiness(
    tmp_path,
) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'worker-status.db'}")
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        app.state.worker_heartbeats["host_metrics_collector"] = datetime.now(UTC)
        response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    payload = response.json()
    assert payload["database_capacity_state"] == "OK"
    assert payload["database_capacity_limit_bytes"] == 2_147_483_648
    workers = payload["background_worker_status"]
    heartbeat_times = payload["background_worker_last_heartbeat_at_utc"]
    assert heartbeat_times["host_metrics_collector"] is not None
    assert heartbeat_times["recovery_worker"] is None
    assert workers["host_metrics_collector"] == "RUNNING"
    assert workers["service_monitor"] == "RUNNING"
    assert workers["alert_engine"] == "RUNNING"
    assert workers["statistical_analysis"] == "RUNNING"
    assert workers["ai_analysis"] == "RUNNING"
    assert workers["recovery_worker"] == "NOT_CONFIGURED"


def test_system_status_marks_unresponsive_worker_loop_stale(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'stale-worker.db'}")
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        app.state.worker_heartbeats["host_metrics_collector"] = datetime.now(UTC) - timedelta(
            seconds=91
        )
        app.state.worker_heartbeats["service_monitor"] = datetime.now(UTC) - timedelta(seconds=91)
        response = client.get("/api/v1/system/status")

    assert response.status_code == 200
    assert response.json()["background_worker_status"]["host_metrics_collector"] == "STALE"
    assert response.json()["background_worker_status"]["service_monitor"] == "STALE"


def test_worker_health_history_is_admin_only_bounded_and_excludes_internal_details(
    tmp_path,
) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'worker-history.db'}",
        worker_health_sample_interval_seconds=60,
    )
    app = create_app(settings, initialize_schema=True)
    sampled_at = datetime.now(UTC).replace(microsecond=0)
    with TestClient(app) as client:
        assert client.get("/api/v1/automation/workers/history").status_code == 401
        _create_admin(app)
        _login(client)
        persist_worker_health_sample(
            app.state.session_factory,
            {"service_monitor": ("RUNNING", sampled_at)},
            sampled_at,
            retention_days=30,
        )
        response = client.get("/api/v1/automation/workers/history?hours=24")
        week_response = client.get("/api/v1/automation/workers/history?hours=168")
        invalid_range = client.get("/api/v1/automation/workers/history?hours=169")

    assert response.status_code == 200
    payload = response.json()
    assert payload["sample_interval_seconds"] == 60
    assert payload["truncated"] is False
    week_payload = week_response.json()
    assert week_response.status_code == 200
    week_start = datetime.fromisoformat(week_payload["from_utc"].replace("Z", "+00:00"))
    week_end = datetime.fromisoformat(week_payload["to_utc"].replace("Z", "+00:00"))
    assert week_end - week_start == timedelta(hours=168)
    assert len(week_payload["items"]) >= 1
    matching_samples = [
        item
        for item in payload["items"]
        if item["worker_name"] == "service_monitor"
        and item["status"] == "RUNNING"
        and datetime.fromisoformat(item["sampled_at_utc"].replace("Z", "+00:00")) == sampled_at
        and datetime.fromisoformat(item["heartbeat_at_utc"].replace("Z", "+00:00")) == sampled_at
    ]
    assert matching_samples
    assert invalid_range.status_code == 422


def test_worker_health_trend_is_admin_only_retention_bounded_and_aggregated(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'worker-trend-api.db'}",
        worker_health_retention_days=30,
    )
    app = create_app(settings, initialize_schema=True)
    sampled_at = datetime.now(UTC).replace(microsecond=0)
    with TestClient(app) as client:
        assert client.get("/api/v1/automation/workers/trend").status_code == 401
        _create_admin(app)
        _login(client)
        persist_worker_health_sample(
            app.state.session_factory,
            {"service_monitor": ("RUNNING", sampled_at)},
            sampled_at,
            retention_days=30,
        )
        response = client.get("/api/v1/automation/workers/trend?days=30")
        invalid_range = client.get("/api/v1/automation/workers/trend?days=31")

    assert response.status_code == 200
    payload = response.json()
    assert payload["bucket_interval_seconds"] == 54_000
    assert payload["source_sample_count"] >= 1
    assert payload["truncated"] is False
    assert any(item["worker_name"] == "service_monitor" for item in payload["items"])
    assert invalid_range.status_code == 422

    short_retention_app = create_app(
        Settings(
            _env_file=None,
            database_url=f"sqlite:///{tmp_path / 'worker-trend-short-retention.db'}",
            worker_health_retention_days=7,
        ),
        initialize_schema=True,
    )
    with TestClient(short_retention_app) as client:
        _create_admin(short_retention_app)
        _login(client)
        unavailable_range = client.get("/api/v1/automation/workers/trend?days=30")
    assert unavailable_range.status_code == 422


def test_backup_automation_status_is_admin_only_and_never_returns_backup_identity(tmp_path) -> None:
    status_file = tmp_path / "summary.json"
    status_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "SUCCEEDED",
                "started_at_utc": "2026-12-28T00:00:00Z",
                "finished_at_utc": "2026-12-28T00:01:00Z",
                "backup_size_bytes": 4096,
                "backup_name": "private-backup-name.db",
                "backup_sha256": "a" * 64,
                "history": [
                    {
                        "status": "FAILED",
                        "started_at_utc": "2026-12-29T00:00:00Z",
                        "finished_at_utc": "2026-12-29T00:01:00Z",
                        "backup_size_bytes": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "restore-verification.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "SUCCEEDED",
                "started_at_utc": "2026-12-29T03:00:00Z",
                "finished_at_utc": "2026-12-29T03:01:00Z",
                "backup_size_bytes": 8192,
                "error_code": None,
                "backup_path": "/private/path/should-not-leak.db",
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'backup-api.db'}",
        backup_automation_status_file=status_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        assert client.get("/api/v1/automation/backup").status_code == 401
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/automation/backup")

    assert response.status_code == 200
    result = response.json()
    assert result["configured"] is True
    assert result["status"] == "STALE"
    assert result["backup_size_bytes"] == 4096
    assert result["history"][0]["status"] == "FAILED"
    assert result["restore_verification"]["status"] == "SUCCEEDED"
    assert result["restore_verification"]["backup_size_bytes"] == 8192
    assert "backup_name" not in result
    assert "backup_sha256" not in result
    assert "private-backup-name.db" not in response.text
    assert "/private/path" not in response.text


def test_backup_automation_status_fails_closed_for_invalid_files(tmp_path) -> None:
    status_file = tmp_path / "invalid-summary.json"
    status_file.write_text('{"schema_version":1,"status":"SUCCEEDED"}', encoding="utf-8")
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'invalid-backup-api.db'}",
        backup_automation_status_file=status_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/automation/backup")
    assert response.status_code == 200
    assert response.json()["status"] == "STATUS_INVALID"
    assert response.json()["history"] == []


def test_backup_automation_status_rejects_invalid_terminal_timestamps(tmp_path) -> None:
    status_file = tmp_path / "invalid-terminal-summary.json"
    status_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "FAILED",
                "started_at_utc": "2027-01-01T00:01:00Z",
                "finished_at_utc": "2027-01-01T00:00:00Z",
                "backup_size_bytes": None,
                "history": [],
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'invalid-terminal-backup-api.db'}",
        backup_automation_status_file=status_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/automation/backup")

    assert response.status_code == 200
    assert response.json()["status"] == "STATUS_INVALID"
    assert response.json()["history"] == []


def test_backup_automation_status_marks_abandoned_running_job_stale(tmp_path) -> None:
    status_file = tmp_path / "stuck-summary.json"
    status_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "RUNNING",
                "started_at_utc": "2026-12-30T00:00:00Z",
                "finished_at_utc": None,
                "backup_size_bytes": None,
                "history": [],
            }
        ),
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'stuck-backup-api.db'}",
        backup_automation_status_file=status_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/automation/backup")
    assert response.status_code == 200
    assert response.json()["status"] == "STALE"
    assert response.json()["restore_verification"]["status"] == "NO_RECORDED_RUN"


def test_operations_report_status_is_admin_protected_and_projects_only_safe_fields(
    tmp_path,
) -> None:
    status_file = tmp_path / "report-status.json"
    status_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "status": "SUCCEEDED",
                "started_at_utc": "2027-01-01T00:00:00Z",
                "finished_at_utc": "2027-01-01T00:01:00Z",
                "report_size_bytes": 8192,
                "history": [
                    {
                        "status": "FAILED",
                        "started_at_utc": "2026-12-31T00:00:00Z",
                        "finished_at_utc": "2026-12-31T00:01:00Z",
                        "report_size_bytes": None,
                    }
                    for _ in range(30)
                ],
                "report_path": "/private/reports/latest.json",
                "report_digest": "a" * 64,
            }
        ),
        encoding="utf-8",
    )
    assert status_file.stat().st_size > 4097
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'report-status-api.db'}",
        operations_report_status_file=status_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        assert client.get("/api/v1/automation/report").status_code == 401
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/automation/report")

    assert response.status_code == 200
    result = response.json()
    assert result["configured"] is True
    assert result["status"] == "SUCCEEDED"
    assert result["report_size_bytes"] == 8192
    assert result["finished_at_utc"] == "2027-01-01T00:01:00Z"
    assert len(result["history"]) == 30
    assert all(run["status"] == "FAILED" for run in result["history"])
    assert "report_path" not in result["history"][0]
    assert "report_path" not in result
    assert "report_digest" not in result
    assert "/private/reports" not in response.text


def test_operations_report_status_fails_closed_for_invalid_payload(tmp_path) -> None:
    status_file = tmp_path / "invalid-report-status.json"
    status_file.write_text(
        '{"schema_version":1,"status":"SUCCEEDED","started_at_utc":"not-a-time"}',
        encoding="utf-8",
    )
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'invalid-report-status-api.db'}",
        operations_report_status_file=status_file,
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        response = client.get("/api/v1/automation/report")
    assert response.status_code == 200
    assert response.json()["status"] == "STATUS_INVALID"


def test_automation_queue_status_is_admin_only_and_projects_aggregates(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'queue-status.db'}")
    app = create_app(settings, initialize_schema=True)
    now = utc_now()
    private_target = "private-target-must-not-be-returned"
    with TestClient(app) as client:
        assert client.get("/api/v1/automation/queues").status_code == 401
        _create_admin(app)
        _login(client)
        with app.state.session_factory() as session:
            session.add(
                AIAnalysisJob(
                    analysis_type="ANOMALY_SUMMARY",
                    target_key=private_target,
                    provider="MOCK",
                    status="PENDING",
                    request_fingerprint="a" * 64,
                    period_start=now - timedelta(hours=1),
                    period_end=now,
                    input_json={"private": "must-not-be-returned"},
                    created_at=now - timedelta(seconds=125),
                )
            )
            session.commit()
            channel = NotificationChannel(
                name="Internal test channel", channel_type="IN_APP", enabled=True, config={}
            )
            notification = Notification(
                notification_type="TEST",
                severity="INFO",
                title="Queue test",
                message="Safe fixture",
            )
            terminal_notification = Notification(
                notification_type="TEST_TERMINAL",
                severity="INFO",
                title="Terminal queue test",
                message="Safe fixture",
            )
            session.add_all((channel, notification, terminal_notification))
            session.flush()
            session.add_all(
                (
                    NotificationDelivery(
                        notification_id=terminal_notification.id,
                        channel_id=channel.id,
                        status="FAILED",
                        attempts=2,
                        created_at=now - timedelta(seconds=125),
                    ),
                    NotificationDelivery(
                        notification_id=notification.id,
                        channel_id=channel.id,
                        status="FAILED",
                        attempts=5,
                        created_at=now - timedelta(seconds=600),
                    ),
                )
            )
            session.commit()
        response = client.get("/api/v1/automation/queues")

    assert response.status_code == 200
    payload = response.json()
    assert {item["queue"] for item in payload["items"]} == {
        "recovery",
        "notifications",
        "ai_analysis",
    }
    ai_queue = next(item for item in payload["items"] if item["queue"] == "ai_analysis")
    assert ai_queue["pending_count"] == 1
    assert ai_queue["oldest_pending_age_seconds"] >= 120
    notification_queue = next(
        item for item in payload["items"] if item["queue"] == "notifications"
    )
    assert notification_queue["pending_count"] == 1
    assert notification_queue["oldest_pending_age_seconds"] >= 120
    assert private_target not in response.text
    assert "must-not-be-returned" not in response.text


def test_analysis_api_is_admin_protected_and_reports_empty_history_safely(tmp_path) -> None:
    settings = Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'analysis-api.db'}")
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        assert client.get("/api/v1/analysis/status").status_code == 401
        _create_admin(app)
        _login(client)
        status = client.get("/api/v1/analysis/status")
        anomalies = client.get("/api/v1/analysis/anomalies")
        trends = client.get("/api/v1/analysis/trends")
        incident_stats = client.get("/api/v1/analysis/incidents")
    assert status.status_code == 200
    assert status.json()["min_samples"] == 30
    assert status.json()["short_baseline_hours"] == 1
    assert anomalies.json()["items"] == []
    assert trends.json()["items"] == []
    assert incident_stats.json()["mean_resolution_seconds"] is None


def test_alert_api_requires_admin_and_csrf_and_keeps_channel_secret_out_of_responses(
    tmp_path,
) -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'alerts-api.db'}",
        notification_allowed_hosts=["notify.example"],
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        assert client.get("/api/v1/alert-rules").status_code == 401
        _create_admin(app)
        _login(client)
        payload = {
            "name": "CPU fixture",
            "rule_type": "CPU",
            "target_type": "HOST",
            "warning_threshold": 80,
            "critical_threshold": 95,
            "duration_seconds": 300,
            "critical_duration_seconds": 180,
            "consecutive_failures": 1,
            "recovery_successes": 2,
            "cooldown_seconds": 300,
            "channel_ids": [],
        }
        denied = client.post(
            "/api/v1/alert-rules", json=payload, headers={"Origin": "https://attacker.invalid"}
        )
        created = client.post(
            "/api/v1/alert-rules", json=payload, headers={"Origin": "http://testserver"}
        )
        channel = client.post(
            "/api/v1/notification-channels",
            json={"name": "fixture telegram", "channel_type": "TELEGRAM", "enabled": False},
            headers={"Origin": "http://testserver"},
        )
        ntfy = client.post(
            "/api/v1/notification-channels",
            json={
                "name": "fixture ntfy",
                "channel_type": "NTFY",
                "enabled": False,
                "server_url": "https://notify.example",
                "topic": "private-topic-fixture",
            },
            headers={"Origin": "http://testserver"},
        )
        listed = client.get("/api/v1/notification-channels")
    assert denied.status_code == 403
    assert created.status_code == 201
    assert created.json()["critical_duration_seconds"] == 180
    assert channel.status_code == 201
    assert ntfy.status_code == 201
    assert "private-topic-fixture" not in ntfy.text
    assert "token" not in listed.text.casefold()
    assert "chat_id" not in listed.text.casefold()
    assert "private-topic-fixture" not in listed.text


def test_incident_and_notification_list_api_serializes_orm_rows(tmp_path) -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        database_url=f"sqlite:///{tmp_path / 'alert-list-api.db'}",
    )
    app = create_app(settings, initialize_schema=True)
    with TestClient(app) as client:
        _create_admin(app)
        _login(client)
        now = utc_now()
        with app.state.session_factory.begin() as session:
            incident = Incident(
                id="incident-fixture",
                rule_name="CPU fixture",
                target_type="HOST",
                target_key="HOST:local",
                status="OPEN",
                severity="CRITICAL",
                first_seen_at=now,
                last_observed_at=now,
                observed_value=96.0,
                cause="synthetic threshold breach",
            )
            session.add(incident)
            session.add(
                Notification(
                    id="notification-fixture",
                    incident_id=incident.id,
                    notification_type="FIRING",
                    severity="CRITICAL",
                    title="CPU fixture",
                    message="synthetic notification",
                )
            )

        incidents = client.get("/api/v1/incidents?limit=5")
        notifications = client.get("/api/v1/notifications?limit=5")
        detail = client.get("/api/v1/incidents/incident-fixture")

    assert incidents.status_code == 200
    assert incidents.json()["items"][0]["id"] == "incident-fixture"
    assert notifications.status_code == 200
    assert notifications.json()["items"][0]["id"] == "notification-fixture"
    assert detail.status_code == 200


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
            "container_count": 1,
            "refresh_duration_ms": 234.5,
            "refresh_in_progress": True,
            "refresh_attempt_duration_ms": 8100.0,
            "refresh_failures_total": 3,
            "consecutive_refresh_failures": 1,
            "last_refresh_error": "TRANSPORT_ERROR",
            "items": [{
                "container_name": "sample",
                "execution_state": "RUNNING",
                "environment": ["PASSWORD=must-not-leak"],
                "inspect": {"Mounts": [{"Source": "/private/data"}]},
                "unrecognized_token": "must-not-leak-either",
            }],
        },
        [],
        {
            "source": "DOCKER_COLLECTOR",
            "quality": "OBSERVED",
            "container_count": 0,
            "refresh_duration_ms": 10**1000,
            "items": [],
        },
        {
            "source": "DOCKER_COLLECTOR",
            "quality": "OBSERVED",
            "container_count": 2,
            "refresh_duration_ms": 12,
            "items": [{"container_name": "sample"}],
        },
        {
            "source": "DOCKER_COLLECTOR",
            "quality": "OBSERVED",
            "container_count": 1,
            "items": [{"container_name": "sample", "cpu_percent": True}],
        },
        {
            "source": "DOCKER_COLLECTOR",
            "quality": "STALE",
            "refresh_failures_total": 1,
            "consecutive_refresh_failures": 1,
            "last_refresh_error": ["secret-bearing-error-message"],
            "items": [],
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
        malformed_shape = client.get("/api/v1/docker/containers")
        malformed_diagnostic = client.get("/api/v1/docker/containers")
        mismatched_count = client.get("/api/v1/docker/containers")
        malformed_metric = client.get("/api/v1/docker/containers")
        malformed_error = client.get("/api/v1/docker/containers")

    assert unknown.json()["source"] == "UNAVAILABLE"
    assert unknown.json()["quality"] == "UNKNOWN"
    assert unknown.json()["items"] == []
    assert stale.json()["source"] == "DOCKER_COLLECTOR"
    assert stale.json()["quality"] == "STALE"
    assert stale.json()["items"][0]["container_name"] == "sample"
    assert "environment" not in stale.json()["items"][0]
    assert "inspect" not in stale.json()["items"][0]
    assert "unrecognized_token" not in stale.text
    assert "must-not-leak" not in stale.text
    assert stale.json()["container_count"] == 1
    assert stale.json()["refresh_duration_ms"] == 234.5
    assert stale.json()["refresh_in_progress"] is True
    assert stale.json()["refresh_attempt_duration_ms"] == 8100.0
    assert stale.json()["refresh_failures_total"] == 3
    assert stale.json()["consecutive_refresh_failures"] == 1
    assert stale.json()["last_refresh_error"] == "TRANSPORT_ERROR"
    assert malformed_shape.json()["source"] == "UNAVAILABLE"
    assert malformed_shape.json()["quality"] == "NOT_CONFIGURED"
    assert malformed_diagnostic.json()["source"] == "UNAVAILABLE"
    assert mismatched_count.json()["source"] == "UNAVAILABLE"
    assert malformed_metric.json()["source"] == "UNAVAILABLE"
    assert malformed_error.json()["source"] == "UNAVAILABLE"
    assert "secret-bearing" not in malformed_error.text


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
