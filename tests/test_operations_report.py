import json
from datetime import UTC, datetime, timedelta

from homepilot.core.config import Settings
from homepilot.db.database import make_readonly_sqlite_engine
from homepilot.db.models import (
    Base,
    Host,
    HostMetricAggregate,
    Incident,
    Service,
    ServiceObservation,
    WorkerHealthSample,
)
from homepilot.operations_report import build_operations_report
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


def test_report_projects_windowed_health_without_service_identity_or_url(tmp_path):
    database = tmp_path / "report.sqlite3"
    engine = create_engine(f"sqlite:///{database}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(UTC).replace(microsecond=0)
    with sessions.begin() as session:
        session.add(
            Host(
                id="fixture-host",
                host_name="sensitive-host-label",
                operating_system="fixture-os",
                collection_mode="HOST_AGENT",
                host_scope="CONTAINER",
            )
        )
        session.add(
            HostMetricAggregate(
                host_id="fixture-host",
                resolution="1h",
                bucket_start=now - timedelta(hours=1),
                observed_samples=10,
                expected_samples=12,
                missing_samples=2,
                quality="PARTIAL",
                cpu_valid_samples=8,
                cpu_avg=25.0,
                cpu_min=1.0,
                cpu_max=71.0,
                memory_valid_samples=10,
                memory_avg_bytes=1000,
                memory_min_bytes=500,
                memory_max_bytes=1500,
                swap_valid_samples=0,
                swap_avg_bytes=None,
                swap_min_bytes=None,
                swap_max_bytes=None,
                disk_valid_samples=0,
                disk_avg_bytes=None,
                disk_min_bytes=None,
                disk_max_bytes=None,
                counter_valid_samples=10,
                counter_reset_count=0,
                network_sent_delta_bytes=100,
                network_received_delta_bytes=200,
            )
        )
        service = Service(
            id="fixture-service",
            name="sensitive-service-name",
            target_url="http://internal.invalid/private/path",
            service_type="HTTP",
            adapter_type="HTTP_HEALTH",
        )
        session.add(service)
        session.add(
            ServiceObservation(
                service_id=service.id,
                observed_at=now - timedelta(minutes=1),
                connection_state="CONNECTED",
                execution_state="IDLE",
                health_state="UNHEALTHY",
                database_state="UNKNOWN",
                source="OBSERVED",
                quality="OBSERVED",
            )
        )
        session.add(
            WorkerHealthSample(
                worker_name="service_monitor",
                sampled_at=now - timedelta(minutes=2),
                status="HEALTHY",
                heartbeat_at=now - timedelta(minutes=2),
            )
        )
        session.add(
            Incident(
                rule_name="fixture rule",
                target_type="SERVICE",
                target_id="fixture-service",
                target_key="fixture-service",
                status="OPEN",
                severity="WARNING",
                first_seen_at=now - timedelta(minutes=5),
                last_observed_at=now - timedelta(minutes=1),
                cause="private incident details must not be included",
            )
        )

    settings = Settings(database_url=f"sqlite:///{database}")
    with sessions() as session:
        report = build_operations_report(session, settings, now=now)
    rendered = json.dumps(report)

    assert report["host_metrics"] == {
        "aggregate_buckets": 1,
        "observed_samples": 10,
        "expected_samples": 12,
        "missing_samples": 2,
        "cpu_average_percent": 25.0,
        "cpu_max_percent": 71.0,
        "memory_average_bytes": 1000,
    }
    assert report["services"] == {"enabled_count": 1, "latest_health_counts": {"UNHEALTHY": 1}}
    assert report["incidents"]["current_status_counts"] == {"OPEN": 1}
    assert report["workers"]["service_monitor"]["status"] == "HEALTHY"
    assert report["backup"]["status"] == "NOT_CONFIGURED"
    assert "sensitive-host-label" not in rendered
    assert "sensitive-service-name" not in rendered
    assert "internal.invalid" not in rendered
    assert "private incident details" not in rendered


def test_report_handles_empty_operational_history_without_fabricating_zero_metrics(tmp_path):
    database = tmp_path / "empty.sqlite3"
    engine = create_engine(f"sqlite:///{database}")
    Base.metadata.create_all(engine)
    settings = Settings(database_url=f"sqlite:///{database}")
    with sessionmaker(engine)() as session:
        report = build_operations_report(session, settings)

    assert report["host_metrics"]["aggregate_buckets"] == 0
    assert report["host_metrics"]["cpu_average_percent"] is None
    assert report["services"]["enabled_count"] == 0
    assert report["workers"] == {}


def test_report_sqlite_engine_is_read_only(tmp_path):
    database = tmp_path / "readonly.sqlite3"
    engine = create_engine(f"sqlite:///{database}")
    Base.metadata.create_all(engine)
    engine.dispose()
    readonly = make_readonly_sqlite_engine(f"sqlite:///{database}")
    try:
        with readonly.connect() as connection:
            assert connection.exec_driver_sql("PRAGMA query_only").scalar_one() == 1
            try:
                connection.exec_driver_sql("CREATE TABLE forbidden_write (id INTEGER)")
            except Exception as exc:
                assert "readonly" in str(exc).casefold()
            else:
                raise AssertionError("report connection unexpectedly allowed a database write")
    finally:
        readonly.dispose()
