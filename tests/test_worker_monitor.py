from datetime import UTC, datetime, timedelta

from homepilot.core.config import Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import Base, WorkerHealthSample
from homepilot.services.worker_monitor import persist_worker_health_sample, read_worker_health_trend
from sqlalchemy import func, select


def test_worker_health_samples_are_idempotent_and_expire_by_retention(tmp_path) -> None:
    engine = make_engine(
        Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'workers.db'}")
    )
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    now = datetime.now(UTC).replace(microsecond=0)
    with session_factory() as session:
        session.add(
            WorkerHealthSample(
                worker_name="service_monitor",
                sampled_at=now - timedelta(days=31),
                status="RUNNING",
                heartbeat_at=now - timedelta(days=31),
            )
        )
        session.commit()

    projection = {
        "service_monitor": ("RUNNING", now),
        "recovery_worker": ("NOT_CONFIGURED", None),
    }
    assert persist_worker_health_sample(session_factory, projection, now, retention_days=30) == 1
    assert persist_worker_health_sample(session_factory, projection, now, retention_days=30) == 0

    with session_factory() as session:
        rows = list(
            session.scalars(select(WorkerHealthSample).order_by(WorkerHealthSample.worker_name))
        )
        count = session.scalar(select(func.count()).select_from(WorkerHealthSample))
    assert count == 2
    assert [(row.worker_name, row.status, row.heartbeat_at) for row in rows] == [
        ("recovery_worker", "NOT_CONFIGURED", None),
        ("service_monitor", "RUNNING", now),
    ]
    engine.dispose()


def test_worker_health_trend_keeps_latest_status_per_worker_bucket_and_is_bounded(tmp_path) -> None:
    engine = make_engine(
        Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'worker-trend.db'}")
    )
    Base.metadata.create_all(engine)
    session_factory = make_session_factory(engine)
    start = datetime(2026, 11, 1, tzinfo=UTC)
    end = start + timedelta(days=30)
    samples = [
        WorkerHealthSample(
            worker_name="service_monitor",
            sampled_at=start + timedelta(hours=1),
            status="RUNNING",
            heartbeat_at=start + timedelta(hours=1),
        ),
        WorkerHealthSample(
            worker_name="service_monitor",
            sampled_at=start + timedelta(hours=10),
            status="STALE",
            heartbeat_at=start + timedelta(hours=9),
        ),
        WorkerHealthSample(
            worker_name="service_monitor",
            sampled_at=start + timedelta(hours=16),
            status="RUNNING",
            heartbeat_at=start + timedelta(hours=16),
        ),
        WorkerHealthSample(
            worker_name="alert_engine",
            sampled_at=start + timedelta(hours=12),
            status="HEALTHY",
            heartbeat_at=start + timedelta(hours=12),
        ),
    ]
    with session_factory() as session:
        session.add_all(samples)
        session.commit()

    rows, source_count, truncated = read_worker_health_trend(
        session_factory, since=start, until=end, bucket_count=48
    )
    limited_rows, limited_count, limited = read_worker_health_trend(
        session_factory, since=start, until=end, bucket_count=48, source_limit=2
    )

    assert source_count == 4
    assert truncated is False
    assert [(name, status) for name, status, _sampled, _heartbeat in rows] == [
        ("alert_engine", "HEALTHY"),
        ("service_monitor", "RUNNING"),
        ("service_monitor", "STALE"),
    ]
    assert limited_count == 2
    assert limited is True
    assert len(limited_rows) <= 2
    engine.dispose()
