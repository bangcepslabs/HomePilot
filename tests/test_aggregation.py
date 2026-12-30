from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.models import Admin, Base, Host, HostMetric, HostMetricAggregate, Service
from homepilot.main import _cleanup_expired, create_app
from homepilot.services.aggregation import aggregate_host_metrics
from sqlalchemy import select


def test_rollups_are_idempotent_weighted_and_counter_reset_aware(tmp_path):
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'aggregate.db'}",
        host_id="aggregate-host",
        collection_mode="MOCK",
        history_interval_seconds=60,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    points = [
        (410, 10, 100, 10, 1000, 100, 100),
        (350, 20, 200, 20, 2000, 150, 150),
        (110, 30, 300, 30, 3000, 200, 200),
        (50, 40, 400, 40, 4000, 20, 25),
    ]
    with app.state.session_factory.begin() as session:
        session.add(
            Host(
                id="aggregate-host",
                first_seen_at=now - timedelta(minutes=11),
                last_seen_at=now,
            )
        )
        for seconds, cpu, memory, swap, disk, sent, received in points:
            session.add(
                HostMetric(
                    host_id="aggregate-host",
                    measured_at=now - timedelta(seconds=seconds),
                    collection_mode="MOCK",
                    host_scope="TEST_FIXTURE",
                    collection_status="RUNNING",
                    quality="MOCK",
                    cpu_percent=cpu,
                    memory_used_bytes=memory,
                    swap_used_bytes=swap,
                    disk_used_bytes=disk,
                    network_bytes_sent=sent,
                    network_bytes_received=received,
                )
            )

    assert aggregate_host_metrics(app.state.session_factory, settings, now) >= 3
    assert aggregate_host_metrics(app.state.session_factory, settings, now) == 0
    with app.state.session_factory() as session:
        five_minute = list(
            session.scalars(
                select(HostMetricAggregate)
                .where(HostMetricAggregate.resolution == "5m")
                .order_by(HostMetricAggregate.bucket_start)
            )
        )
        hourly = session.scalar(
            select(HostMetricAggregate).where(HostMetricAggregate.resolution == "1h")
        )
    assert len(five_minute) == 2
    assert five_minute[1].cpu_avg == 35
    assert five_minute[1].cpu_min == 30
    assert five_minute[1].cpu_max == 40
    assert five_minute[1].counter_reset_count == 1
    assert five_minute[1].network_sent_delta_bytes == 50
    assert hourly is not None
    assert hourly.cpu_avg == 25
    assert hourly.memory_avg_bytes == 250
    assert hourly.observed_samples == 4
    assert hourly.missing_samples == 56

    with app.state.session_factory.begin() as session:
        session.add(
            HostMetric(
                host_id="aggregate-host",
                measured_at=now - timedelta(minutes=3),
                collection_mode="MOCK",
                host_scope="TEST_FIXTURE",
                collection_status="RUNNING",
                quality="MOCK",
                cpu_percent=50,
                memory_used_bytes=500,
                swap_used_bytes=50,
                disk_used_bytes=5000,
            )
        )
    assert aggregate_host_metrics(app.state.session_factory, settings, now) > 0
    assert aggregate_host_metrics(app.state.session_factory, settings, now) == 0
    with app.state.session_factory() as session:
        late_buckets = list(
            session.scalars(
                select(HostMetricAggregate)
                .where(HostMetricAggregate.resolution == "5m")
                .order_by(HostMetricAggregate.bucket_start)
            )
        )
    late_bucket = late_buckets[-1]
    assert late_bucket.observed_samples == 3
    assert late_bucket.cpu_avg == 40


def test_aggregate_history_chooses_resolution_and_requires_admin(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'aggregate-api.db'}",
        host_id="aggregate-host",
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    now = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
    # Seed the observed host before TestClient startup launches the collector loop.
    with app.state.session_factory.begin() as session:
        session.add(Host(id="aggregate-host", first_seen_at=now, last_seen_at=now))
    with TestClient(app) as client:
        denied = client.get("/api/v1/host/metrics/aggregates")
        with app.state.session_factory.begin() as session:
            session.add(Admin(username="admin", password_hash=hash_password("one-time-test")))
            session.add(
                HostMetricAggregate(
                    host_id="aggregate-host",
                    resolution="5m",
                    bucket_start=now - timedelta(minutes=5),
                    observed_samples=4,
                    expected_samples=5,
                    missing_samples=1,
                    quality="PARTIAL",
                    cpu_valid_samples=4,
                    cpu_avg=25,
                    cpu_min=10,
                    cpu_max=40,
                    memory_valid_samples=4,
                    memory_avg_bytes=250,
                    swap_valid_samples=4,
                    swap_avg_bytes=25,
                    disk_valid_samples=4,
                    disk_avg_bytes=2500,
                    counter_valid_samples=3,
                    counter_reset_count=1,
                    network_sent_delta_bytes=150,
                    network_received_delta_bytes=155,
                )
            )
        login = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "one-time-test"},
            headers={"Origin": "http://testserver"},
        )
        assert login.status_code == 200
        response = client.get(
            "/api/v1/host/metrics/aggregates",
            params={
                "start": (now - timedelta(minutes=15)).isoformat(),
                "end": now.isoformat(),
                "resolution": "auto",
            },
        )
    assert denied.status_code == 401
    assert response.status_code == 200
    assert response.json()["resolution"] == "5m"
    assert response.json()["items"][0]["missing_samples"] == 1


def test_cleanup_prunes_expired_aggregate_rows_in_batches_without_removing_services(tmp_path):
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'aggregate-retention.db'}",
        aggregate_5m_retention_days=1,
        aggregate_1h_retention_days=2,
        aggregate_1d_retention_days=3,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    with app.state.session_factory.begin() as session:
        session.add(Host(id="retention-host", first_seen_at=now, last_seen_at=now))
        session.add(
            Service(
                id="retained-service",
                name="Current service",
                service_type="CUSTOM",
                adapter_type="MOCK",
                enabled=True,
            )
        )
        for resolution, old_bucket, current_bucket in (
            ("5m", now - timedelta(days=2), now),
            ("1h", now - timedelta(days=4), now),
            ("1d", now - timedelta(days=5), now),
        ):
            for bucket in (old_bucket, current_bucket):
                session.add(
                    HostMetricAggregate(
                        host_id="retention-host",
                        resolution=resolution,
                        bucket_start=bucket,
                        observed_samples=1,
                        expected_samples=1,
                        missing_samples=0,
                        quality="COMPLETE",
                        cpu_valid_samples=1,
                        cpu_avg=10,
                        memory_valid_samples=1,
                        memory_avg_bytes=100,
                        swap_valid_samples=1,
                        swap_avg_bytes=0,
                        disk_valid_samples=1,
                        disk_avg_bytes=1000,
                        counter_valid_samples=0,
                        counter_reset_count=0,
                    )
                )
    _cleanup_expired(app)
    with app.state.session_factory() as session:
        remaining = list(session.scalars(select(HostMetricAggregate)))
        service = session.get(Service, "retained-service")
    assert {(item.resolution, item.bucket_start) for item in remaining} == {
        ("5m", now),
        ("1h", now),
        ("1d", now),
    }
    assert service is not None and service.enabled
