"""Persist a small, bounded history of background loop liveness."""

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert

from homepilot.db.models import WorkerHealthSample
from homepilot.services.worker_heartbeat import (
    sleep_with_worker_heartbeat,
    touch_worker_heartbeat,
    worker_status_projection,
)

logger = logging.getLogger(__name__)


def persist_worker_health_sample(
    session_factory, projection, sampled_at: datetime, retention_days: int
) -> int:
    rows = [
        {
            "worker_name": name,
            "sampled_at": sampled_at,
            "status": status,
            "heartbeat_at": heartbeat_at,
        }
        for name, (status, heartbeat_at) in projection.items()
    ]
    with session_factory() as session:
        if rows:
            statement = insert(WorkerHealthSample).values(rows)
            session.execute(
                statement.on_conflict_do_nothing(
                    index_elements=[WorkerHealthSample.worker_name, WorkerHealthSample.sampled_at]
                )
            )
        cutoff = sampled_at - timedelta(days=retention_days)
        deleted = (
            session.execute(
                delete(WorkerHealthSample).where(WorkerHealthSample.sampled_at < cutoff)
            ).rowcount
            or 0
        )
        session.commit()
        return deleted


def read_worker_health_history(session_factory, *, since: datetime, limit: int = 10_000):
    with session_factory() as session:
        return list(
            session.scalars(
                select(WorkerHealthSample)
                .where(WorkerHealthSample.sampled_at >= since)
                .order_by(WorkerHealthSample.sampled_at.desc(), WorkerHealthSample.worker_name)
                .limit(limit + 1)
            )
        )


def read_worker_health_trend(
    session_factory,
    *,
    since: datetime,
    until: datetime,
    bucket_count: int = 48,
    source_limit: int = 500_000,
) -> tuple[list[tuple[str, str, datetime, datetime | None]], int, bool]:
    """Return the latest sample per worker per time bucket with bounded output."""
    if bucket_count < 1 or until <= since:
        return [], 0, False
    bucket_seconds = (until - since).total_seconds() / bucket_count
    latest: dict[tuple[str, int], tuple[str, str, datetime, datetime | None]] = {}
    observed = 0
    truncated = False
    with session_factory() as session:
        statement = (
            select(
                WorkerHealthSample.worker_name,
                WorkerHealthSample.status,
                WorkerHealthSample.sampled_at,
                WorkerHealthSample.heartbeat_at,
            )
            .where(
                WorkerHealthSample.sampled_at >= since,
                WorkerHealthSample.sampled_at <= until,
            )
            .order_by(WorkerHealthSample.sampled_at.desc(), WorkerHealthSample.worker_name)
        )
        for row in session.execute(statement):
            if observed >= source_limit:
                truncated = True
                break
            observed += 1
            sampled_at = row.sampled_at
            bucket = min(
                bucket_count - 1,
                max(0, int((sampled_at - since).total_seconds() / bucket_seconds)),
            )
            key = (row.worker_name, bucket)
            # Descending query order makes the first row the newest sample in each bucket.
            latest.setdefault(
                key,
                (row.worker_name, row.status, sampled_at, row.heartbeat_at),
            )
    rows = sorted(latest.values(), key=lambda item: (item[0], -item[2].timestamp()))
    return rows, observed, truncated


async def worker_health_monitor_loop(app) -> None:
    """Sample all loop states at a bounded cadence; never block API requests on writes."""
    interval = app.state.settings.worker_health_sample_interval_seconds
    retention_days = app.state.settings.worker_health_retention_days
    while True:
        touch_worker_heartbeat(app, "worker_health_monitor")
        sampled_at = datetime.now(UTC)
        try:
            projection = worker_status_projection(app, now=sampled_at)
            write_task = asyncio.create_task(
                asyncio.to_thread(
                    persist_worker_health_sample,
                    app.state.session_factory,
                    projection,
                    sampled_at,
                    retention_days,
                )
            )
            try:
                deleted = await asyncio.shield(write_task)
            except asyncio.CancelledError:
                await write_task
                raise
            if deleted:
                logger.info("expired worker health samples removed", extra={"row_count": deleted})
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning(
                "worker health snapshot failed",
                extra={"error_type": type(exc).__name__},
            )
        await sleep_with_worker_heartbeat(app, "worker_health_monitor", interval)
