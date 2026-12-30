from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect

from alembic import command


def test_migrations_create_and_drop_current_schema(tmp_path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert {
            "hosts",
            "host_metrics",
            "admins",
            "auth_sessions",
            "login_throttles",
            "services",
            "service_observations",
            "health_check_history",
            "service_events",
            "container_metrics",
            "host_metric_aggregates",
            "alert_rules",
            "alert_rule_states",
            "incidents",
            "notification_channels",
            "notifications",
            "notification_deliveries",
            "recovery_policies",
            "action_requests",
            "action_approvals",
            "action_attempts",
            "maintenance_windows",
            "audit_logs",
            "analysis_runs",
            "anomaly_events",
            "trend_estimates",
            "ai_analysis_jobs",
            "ai_worker_leases",
            "ai_analysis_reports",
            "ai_provider_settings",
            "ai_usage_records",
            "worker_health_samples",
        } <= set(inspector.get_table_names())
        indexes = {item["name"] for item in inspector.get_indexes("host_metrics")}
        assert "ix_host_metrics_host_measured" in indexes
        assert "ix_host_metrics_measured" in indexes
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine(database_url)
    try:
        assert "host_metrics" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_phase_one_database_upgrade_preserves_existing_host_data(tmp_path) -> None:
    from sqlalchemy import text

    database_url = f"sqlite:///{(tmp_path / 'upgrade.db').as_posix()}"
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    expected_head = ScriptDirectory.from_config(config).get_current_head()
    command.upgrade(config, "bd5b67a67b7f")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO hosts (id, first_seen_at, last_seen_at) "
                    "VALUES ('fixture-host', '2026-12-18 00:00:00', '2026-12-18 00:00:00')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            host_id = connection.execute(text("SELECT id FROM hosts")).scalar_one()
            assert host_id == "fixture-host"
            assert (
                connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                == expected_head
            )
            action_columns = {
                column["name"] for column in inspect(connection).get_columns("action_requests")
            }
            assert "worker_id" in action_columns
            assert "verification_deadline_at" in action_columns
            assert "verification_last_observation_id" in action_columns
            observation_columns = {
                column["name"] for column in inspect(connection).get_columns("service_observations")
            }
            assert {"collection_started_at", "target_snapshot"} <= observation_columns
            columns = {
                column["name"] for column in inspect(connection).get_columns("auth_sessions")
            }
            assert "last_reauthenticated_at" in columns
            host_metric_columns = {
                column["name"] for column in inspect(connection).get_columns("host_metrics")
            }
            assert {
                "cpu_load_average",
                "disk_read_bytes",
                "disk_write_bytes",
                "agent_id",
                "agent_version",
                "agent_sequence",
            } <= host_metric_columns
            assert "uq_host_metrics_agent_sequence" in {
                index["name"] for index in inspect(connection).get_indexes("host_metrics")
            }
    finally:
        engine.dispose()


def test_phase_six_to_seven_migration_preserves_monitoring_rows_and_adds_ai_storage(
    tmp_path,
) -> None:
    import secrets
    from datetime import timedelta

    from fastapi.testclient import TestClient
    from homepilot.core.auth import hash_password
    from homepilot.core.config import Settings
    from homepilot.db.database import make_session_factory
    from homepilot.db.models import (
        ActionAttempt,
        ActionRequest,
        Admin,
        Host,
        HostMetric,
        HostMetricAggregate,
        Incident,
        Notification,
        NotificationChannel,
        NotificationDelivery,
        RecoveryPolicy,
        Service,
        ServiceObservation,
        utc_now,
    )
    from homepilot.main import create_app
    from homepilot.services.ai_analysis import process_one, request_job
    from sqlalchemy import func, select

    database_url = f"sqlite:///{(tmp_path / 'phase6-to-phase7-preserve.db').as_posix()}"
    test_password = secrets.token_urlsafe(32)
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    now = utc_now()
    try:
        from sqlalchemy.orm import sessionmaker

        factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
        with factory.begin() as session:
            session.add_all(
                [
                    Admin(
                        id="phase6-admin",
                        username="phase6-migration-admin",
                        password_hash=hash_password(test_password),
                    ),
                    Host(id="phase6-host"),
                    Service(
                        id="phase6-service",
                        name="Phase 6 fixture service",
                        service_type="APPLICATION",
                        host_id="phase6-host",
                        adapter_type="HTTP",
                        target_url="http://127.0.0.1:19999/health",
                    ),
                    NotificationChannel(
                        id="phase6-channel", name="Internal test", channel_type="IN_APP"
                    ),
                    Incident(
                        id="phase6-incident",
                        rule_name="Migration fixture rule",
                        target_type="SERVICE",
                        target_id="phase6-service",
                        target_key="service:phase6-service",
                        severity="WARNING",
                        first_seen_at=now,
                        last_observed_at=now,
                        cause="synthetic migration fixture",
                    ),
                ]
            )
            session.add_all(
                [
                    HostMetric(
                        id="phase6-metric",
                        host_id="phase6-host",
                        measured_at=now,
                        collection_mode="LOCAL_PROCESS",
                        host_scope="synthetic-test",
                        collection_status="RUNNING",
                        quality="GOOD",
                        cpu_percent=21.0,
                    ),
                    HostMetricAggregate(
                        host_id="phase6-host",
                        resolution="5m",
                        bucket_start=now - timedelta(minutes=5),
                        observed_samples=1,
                        expected_samples=1,
                        missing_samples=0,
                        quality="GOOD",
                        cpu_valid_samples=1,
                        cpu_avg=21,
                        cpu_min=21,
                        cpu_max=21,
                        memory_valid_samples=0,
                        swap_valid_samples=0,
                        disk_valid_samples=0,
                        counter_valid_samples=0,
                        counter_reset_count=0,
                    ),
                    ServiceObservation(
                        id="phase6-observation",
                        service_id="phase6-service",
                        observed_at=now,
                        source="PHASE6_FIXTURE",
                        health_state="HEALTHY",
                        execution_state="RUNNING",
                        quality="OBSERVED",
                    ),
                    RecoveryPolicy(id="phase6-policy", service_id="phase6-service", enabled=False),
                ]
            )
            session.add(
                Notification(
                    id="phase6-notification",
                    incident_id="phase6-incident",
                    notification_type="INCIDENT_OPENED",
                    severity="WARNING",
                    title="Synthetic incident",
                    message="Migration fixture only",
                )
            )
            session.add(
                ActionRequest(
                    id="phase6-action",
                    service_id="phase6-service",
                    target_snapshot="fixture-v1",
                    action_type="RESTART",
                    execution_mode="DRY_RUN",
                    status="QUEUED",
                    request_admin_id="phase6-admin",
                    requested_at=now,
                    idempotency_key="phase6-migration-action",
                )
            )
            session.add(
                NotificationDelivery(
                    id="phase6-delivery",
                    notification_id="phase6-notification",
                    channel_id="phase6-channel",
                    status="PENDING",
                    created_at=now,
                    next_attempt_at=now,
                )
            )
            session.add(
                ActionAttempt(
                    id="phase6-attempt",
                    action_request_id="phase6-action",
                    service_id="phase6-service",
                    attempt_number=1,
                    status="PENDING",
                    started_at=now,
                )
            )
        command.upgrade(config, "head")

        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=database_url,
            ai_provider="RULE",
            ai_target_cooldown_minutes=0,
        )
        factory = make_session_factory(engine)
        with factory() as session:
            assert session.scalar(select(HostMetric.id)) == "phase6-metric"
            assert session.scalar(select(HostMetricAggregate.host_id)) == "phase6-host"
            assert session.scalar(select(ServiceObservation.id)) == "phase6-observation"
            assert session.scalar(select(Incident.id)) == "phase6-incident"
            assert session.scalar(select(NotificationDelivery.id)) == "phase6-delivery"
            assert session.scalar(select(RecoveryPolicy.id)) == "phase6-policy"
            assert session.scalar(select(ActionRequest.id)) == "phase6-action"
            assert session.scalar(select(ActionAttempt.id)) == "phase6-attempt"
            delivery = session.get(NotificationDelivery, "phase6-delivery")
            assert delivery.notification_id == "phase6-notification"
            assert delivery.channel_id == "phase6-channel"

        job, deduplicated = request_job(
            factory,
            settings,
            "INCIDENT_ANALYSIS",
            "service:phase6-service",
            now - timedelta(hours=1),
            now + timedelta(seconds=1),
        )
        assert not deduplicated and process_one(factory, settings)
        with factory() as session:
            assert session.get(type(job), job.id).status == "SUCCEEDED"
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(NotificationDelivery)
                    .where(NotificationDelivery.id == "phase6-delivery")
                )
                == 1
            )

        app = create_app(settings, initialize_schema=False)
        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={
                    "username": "phase6-migration-admin",
                    "password": test_password,
                },
                headers={"Origin": "http://testserver"},
            )
            assert login.status_code == 200
            assert client.get("/api/v1/services?limit=20").status_code == 200
            assert client.get("/api/v1/incidents?limit=20").status_code == 200
            assert client.get("/api/v1/recovery/actions?limit=20").status_code == 200
            assert client.get("/api/v1/ai/jobs?limit=20").status_code == 200
    finally:
        engine.dispose()


def test_phase_six_b_worker_migration_preserves_queued_action(tmp_path) -> None:
    from sqlalchemy import text

    database_url = f"sqlite:///{(tmp_path / 'phase6-worker-upgrade.db').as_posix()}"
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "138d874eb9a8")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO admins (id, username, password_hash, enabled, created_at) "
                    "VALUES ('migration-admin', 'migration-admin', 'test-hash', 1, "
                    "'2026-12-28 00:00:00')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO services (id, name, service_type, host_id, adapter_type, "
                    "check_interval_seconds, timeout_seconds, failure_threshold, "
                    "recovery_threshold, enabled, registered_at, modified_at) "
                    "VALUES ('migration-service', 'Migration fixture', 'APPLICATION', "
                    "'local', 'HTTP', 30, 3, 3, 2, 1, '2026-12-28 00:00:00', "
                    "'2026-12-28 00:00:00')"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO action_requests (id, service_id, target_snapshot, action_type, "
                    "execution_mode, status, request_admin_id, requested_at, idempotency_key) "
                    "VALUES ('migration-action', 'migration-service', 'snapshot-v1', 'RESTART', "
                    "'MANUAL_APPROVAL', 'QUEUED', 'migration-admin', "
                    "'2026-12-28 00:00:00', 'migration-queued-action-001')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            action = connection.execute(
                text(
                    "SELECT id, status, worker_id, target_snapshot FROM action_requests "
                    "WHERE id='migration-action'"
                )
            ).one()
            assert tuple(action) == ("migration-action", "QUEUED", None, "snapshot-v1")
    finally:
        engine.dispose()
