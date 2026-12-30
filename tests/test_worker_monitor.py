from datetime import UTC, datetime, timedelta

from homepilot.core.config import Settings
from homepilot.db.database import make_engine, make_session_factory
from homepilot.db.models import Base, WorkerHealthSample
from homepilot.services.worker_monitor import persist_worker_health_sample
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
