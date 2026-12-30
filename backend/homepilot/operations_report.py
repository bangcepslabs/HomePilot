"""Create a privacy-limited, read-only operational snapshot for scheduled reports."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from homepilot.api.routes import _read_backup_automation_summary
from homepilot.core.config import get_settings
from homepilot.db.database import (
    make_readonly_sqlite_engine,
    make_session_factory,
    sqlite_file_sizes,
)
from homepilot.db.models import (
    HostMetricAggregate,
    Incident,
    Service,
    ServiceObservation,
    WorkerHealthSample,
)


def _number(value: float | int | None) -> float | int | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def build_operations_report(session, settings, *, now: datetime | None = None) -> dict:
    """Project operational counts and trends without names, URLs, or credentials."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    start = current - timedelta(hours=24)
    aggregates = list(
        session.scalars(
            select(HostMetricAggregate).where(
                HostMetricAggregate.resolution == "1h",
                HostMetricAggregate.bucket_start >= start,
                HostMetricAggregate.bucket_start <= current,
            )
        )
    )
    cpu_samples = sum(row.cpu_valid_samples for row in aggregates)
    memory_samples = sum(row.memory_valid_samples for row in aggregates)
    cpu_weighted = sum((row.cpu_avg or 0) * row.cpu_valid_samples for row in aggregates)
    memory_weighted = sum(
        (row.memory_avg_bytes or 0) * row.memory_valid_samples for row in aggregates
    )
    expected_samples = sum(row.expected_samples for row in aggregates)
    observed_samples = sum(row.observed_samples for row in aggregates)
    missing_samples = sum(row.missing_samples for row in aggregates)

    latest_observations = (
        select(
            ServiceObservation.service_id.label("service_id"),
            ServiceObservation.health_state.label("health_state"),
            func.row_number()
            .over(
                partition_by=ServiceObservation.service_id,
                order_by=(ServiceObservation.observed_at.desc(), ServiceObservation.id.desc()),
            )
            .label("row_number"),
        )
        .join(Service, Service.id == ServiceObservation.service_id)
        .where(Service.enabled.is_(True))
        .subquery()
    )
    service_states = {
        state: count
        for state, count in session.execute(
            select(latest_observations.c.health_state, func.count())
            .where(latest_observations.c.row_number == 1)
            .group_by(latest_observations.c.health_state)
        )
    }
    enabled_services = int(
        session.scalar(select(func.count()).select_from(Service).where(Service.enabled.is_(True)))
        or 0
    )

    worker_rows = session.execute(
        select(
            WorkerHealthSample.worker_name,
            WorkerHealthSample.status,
            WorkerHealthSample.sampled_at,
        )
        .where(WorkerHealthSample.sampled_at >= start)
        .order_by(WorkerHealthSample.worker_name, WorkerHealthSample.sampled_at.desc())
    )
    workers: dict[str, dict] = {}
    for name, status, sampled_at in worker_rows:
        if name in workers:
            continue
        workers[name] = {
            "status": status,
            "sampled_at_utc": sampled_at.astimezone(UTC).isoformat(),
            "age_seconds": max(0, int((current - sampled_at.astimezone(UTC)).total_seconds())),
        }

    incident_counts = {
        status: count
        for status, count in session.execute(
            select(Incident.status, func.count()).group_by(Incident.status)
        )
    }
    recent_incidents = int(
        session.scalar(
            select(func.count()).select_from(Incident).where(Incident.first_seen_at >= start)
        )
        or 0
    )
    resolved_recently = int(
        session.scalar(
            select(func.count())
            .select_from(Incident)
            .where(Incident.resolved_at.is_not(None), Incident.resolved_at >= start)
        )
        or 0
    )
    database_size, wal_size = sqlite_file_sizes(settings.database_url)
    backup = _read_backup_automation_summary(settings.backup_automation_status_file)
    backup_history = backup.history
    return {
        "schema_version": 1,
        "generated_at_utc": current.isoformat(),
        "window_hours": 24,
        "database": {"size_bytes": database_size, "wal_size_bytes": wal_size},
        "host_metrics": {
            "aggregate_buckets": len(aggregates),
            "observed_samples": observed_samples,
            "expected_samples": expected_samples,
            "missing_samples": missing_samples,
            "cpu_average_percent": round(cpu_weighted / cpu_samples, 2) if cpu_samples else None,
            "cpu_max_percent": max(
                (value for row in aggregates if (value := _number(row.cpu_max)) is not None),
                default=None,
            ),
            "memory_average_bytes": round(memory_weighted / memory_samples)
            if memory_samples
            else None,
        },
        "services": {"enabled_count": enabled_services, "latest_health_counts": service_states},
        "incidents": {
            "current_status_counts": incident_counts,
            "opened_in_window": recent_incidents,
            "resolved_in_window": resolved_recently,
        },
        "workers": workers,
        "backup": {
            "configured": backup.configured,
            "status": backup.status,
            "finished_at_utc": backup.finished_at_utc.isoformat()
            if backup.finished_at_utc
            else None,
            "age_seconds": backup.age_seconds,
            "size_bytes": backup.backup_size_bytes,
            "recent_run_count": len(backup_history),
            "recent_failed_runs": sum(run.status == "FAILED" for run in backup_history),
            "restore_verification_status": backup.restore_verification.status
            if backup.restore_verification
            else "NOT_RECORDED",
        },
    }


def main() -> int:
    settings = get_settings()
    engine = make_readonly_sqlite_engine(settings.database_url)
    try:
        with make_session_factory(engine)() as session:
            report = build_operations_report(session, settings)
        print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
        return 0
    except Exception:
        print("Unable to create a HomePilot operations report.", file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
