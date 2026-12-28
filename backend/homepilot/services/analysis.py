"""Bounded statistical analysis over existing HomePilot observations."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from statistics import median

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from homepilot.db.models import (
    ActionRequest,
    AnalysisRun,
    AnomalyEvent,
    ContainerMetric,
    Host,
    HostMetric,
    HostMetricAggregate,
    Incident,
    Service,
    ServiceObservation,
    TrendEstimate,
    utc_now,
)

ALGORITHM_VERSION = "stat-v1"
METRIC_FIELDS = {
    "host": {
        "cpu_percent": "cpu_percent",
        "memory_percent": "memory_percent",
        "disk_percent": "disk_percent",
        "swap_percent": "swap_percent",
    },
    "service": {"response_ms": "response_ms"},
    "container": {"cpu_percent": "cpu_percent", "memory_usage_bytes": "memory_usage_bytes"},
}


def _robust_score(value: float, values: list[float]) -> tuple[float, float, float] | None:
    center = median(values)
    mad = median([abs(item - center) for item in values])
    if mad == 0:
        return None
    scale = 1.4826 * mad
    return center, scale, abs(value - center) / scale


def _linear_slope(points: list[tuple[datetime, float]]) -> float | None:
    if len(points) < 2:
        return None
    origin = points[0][0].astimezone(UTC).timestamp()
    xs = [(at.astimezone(UTC).timestamp() - origin) / 3600 for at, _ in points]
    ys = [value for _, value in points]
    mean_x, mean_y = sum(xs) / len(xs), sum(ys) / len(ys)
    denominator = sum((x - mean_x) ** 2 for x in xs)
    if denominator <= 0:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True)) / denominator


def _dedupe(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _host_series(session: Session, host_id: str, since: datetime):
    rows = session.scalars(
        select(HostMetric)
        .where(HostMetric.host_id == host_id, HostMetric.measured_at >= since)
        .order_by(HostMetric.measured_at.desc())
        .limit(5000)
    ).all()
    grouped: dict[tuple[str, str], list[HostMetric]] = {}
    for row in rows:
        if row.quality not in {"GOOD", "OBSERVED"} or row.collection_status != "SUCCESS":
            continue
        grouped.setdefault((row.collection_mode, row.host_scope), []).append(row)
    return [
        ("host", host_id, host_id, mode, scope, row.measured_at, row.id, row)
        for (mode, scope), group in grouped.items()
        for row in reversed(group)
    ]


def _service_series(session: Session, since: datetime):
    services = session.scalars(
        select(Service).where(Service.enabled.is_(True)).order_by(Service.id).limit(100)
    ).all()
    points = []
    for service in services:
        rows = session.scalars(
            select(ServiceObservation)
            .where(
                ServiceObservation.service_id == service.id,
                ServiceObservation.observed_at >= since,
            )
            .order_by(ServiceObservation.observed_at.desc())
            .limit(5000)
        ).all()
        points.extend(
            (
                "service",
                service.id,
                service.name,
                observation.source,
                observation.target_snapshot or "target-unknown",
                observation.observed_at,
                observation.id,
                observation,
            )
            for observation in reversed(rows)
            if observation.quality in {"GOOD", "OBSERVED"}
            and observation.health_state != "STALE"
            and observation.source != "UNAVAILABLE"
        )
    return points


def _container_series(session: Session, since: datetime):
    rows = session.scalars(
        select(ContainerMetric)
        .where(ContainerMetric.measured_at >= since)
        .order_by(ContainerMetric.measured_at.desc())
        .limit(10000)
    ).all()
    return [
        (
            "container",
            row.container_id,
            row.container_name,
            row.source,
            "docker-observed",
            row.measured_at,
            row.id,
            row,
        )
        for row in reversed(rows)
        if row.quality in {"GOOD", "OBSERVED"}
    ]


def _aggregate_trends(
    session: Session,
    *,
    host_id: str,
    now: datetime,
    baseline_hours: int,
    min_samples: int,
    freshness_seconds: int,
) -> None:
    resolution = "5m" if baseline_hours <= 168 else "1h"
    since = now - timedelta(hours=baseline_hours)
    rows = session.scalars(
        select(HostMetricAggregate)
        .where(
            HostMetricAggregate.host_id == host_id,
            HostMetricAggregate.resolution == resolution,
            HostMetricAggregate.bucket_start >= since,
            HostMetricAggregate.bucket_start <= now,
            HostMetricAggregate.quality == "COMPLETE",
        )
        .order_by(HostMetricAggregate.bucket_start)
        .limit(2000)
    ).all()
    if not rows:
        return
    host = session.get(Host, host_id)
    latest_raw = session.scalar(
        select(HostMetric)
        .where(HostMetric.host_id == host_id)
        .order_by(HostMetric.measured_at.desc())
        .limit(1)
    )
    capacities = {
        "memory_used_bytes": host.memory_total_bytes if host else None,
        "disk_used_bytes": latest_raw.disk_total_bytes if latest_raw else None,
    }
    metrics = {
        "cpu_percent": lambda row: row.cpu_avg if row.cpu_valid_samples else None,
        "memory_used_bytes": lambda row: row.memory_avg_bytes if row.memory_valid_samples else None,
        "disk_used_bytes": lambda row: row.disk_avg_bytes if row.disk_valid_samples else None,
    }
    for metric, value_for in metrics.items():
        points = [(row.bucket_start, value_for(row)) for row in rows if value_for(row) is not None]
        if not points:
            continue
        latest_at, latest = points[-1]
        slope = _linear_slope([(at, float(value)) for at, value in points])
        threshold = (
            90.0
            if metric == "cpu_percent"
            else (capacities[metric] * 0.9 if capacities[metric] else None)
        )
        if metric == "cpu_percent":
            hours_to_threshold = (
                (threshold - float(latest)) / slope
                if threshold and slope and slope > 0 and float(latest) < threshold
                else None
            )
        else:
            hours_to_threshold = (
                (float(threshold) - float(latest)) / slope
                if threshold and slope and slope > 0 and float(latest) < float(threshold)
                else None
            )
        fresh = latest_at >= now - timedelta(seconds=freshness_seconds + 3600)
        count = len(points)
        item_status = (
            "STALE"
            if not fresh
            else "INSUFFICIENT_DATA"
            if count < min_samples
            else "FORECAST_AVAILABLE"
            if hours_to_threshold is not None
            else "INCREASING"
            if slope and slope > 1e-9
            else "DECREASING"
            if slope and slope < -1e-9
            else "FLAT"
        )
        trend = session.scalar(
            select(TrendEstimate).where(
                TrendEstimate.target_type == "host",
                TrendEstimate.target_id == host_id,
                TrendEstimate.metric == metric,
                TrendEstimate.source == "AGGREGATE",
                TrendEstimate.scope == resolution,
            )
        )
        values = {
            "target_name": host_id,
            "algorithm_version": ALGORITHM_VERSION,
            "computed_at": now,
            "window_start": points[0][0],
            "window_end": latest_at,
            "sample_count": count,
            "current_value": float(latest),
            "slope_per_hour": slope,
            "threshold_value": float(threshold) if threshold is not None else None,
            "hours_to_threshold": hours_to_threshold,
            "status": item_status,
            "quality": "OBSERVED" if fresh and count >= min_samples else "LOW_SAMPLE_COUNT",
        }
        if trend is None:
            session.add(
                TrendEstimate(
                    target_type="host",
                    target_id=host_id,
                    metric=metric,
                    source="AGGREGATE",
                    scope=resolution,
                    **values,
                )
            )
        else:
            for field, value in values.items():
                setattr(trend, field, value)


def run_analysis(
    session_factory: sessionmaker[Session],
    *,
    now: datetime | None = None,
    min_samples: int = 30,
    short_baseline_hours: int = 1,
    baseline_hours: int = 24,
    host_id: str = "local",
    retention_days: int = 365,
    freshness_seconds: int = 120,
) -> dict:
    """Analyze fresh, observed points and persist bounded, idempotent snapshots."""
    now = (now or utc_now()).astimezone(UTC)
    since = now - timedelta(hours=baseline_hours)
    with session_factory() as session:
        run = AnalysisRun(
            started_at=now,
            status="RUNNING",
            algorithm_version=ALGORITHM_VERSION,
            baseline_hours=baseline_hours,
        )
        session.add(run)
        session.flush()
        series = (
            _host_series(session, host_id, since)
            + _service_series(session, since)
            + _container_series(session, since)
        )
        grouped: dict[tuple[str, str, str, str, str, str], list[tuple]] = {}
        for point in series:
            target_type, target_id, name, source, scope, *_ = point
            grouped.setdefault((target_type, target_id, name, source, scope, ""), []).append(point)
        anomaly_count = 0
        sample_count = 0
        for key, points in grouped.items():
            target_type, target_id, name, source, scope, _ = key
            points.sort(key=lambda point: point[5])
            fields = METRIC_FIELDS[target_type]
            for metric, field in fields.items():
                valued = [
                    (p[5], p[6], getattr(p[7], field))
                    for p in points
                    if getattr(p[7], field, None) is not None
                ]
                if not valued:
                    continue
                sample_count += len(valued)
                latest_at, observation_id, latest = valued[-1]
                window_start = valued[0][0]
                trend_points = [(at, float(value)) for at, _, value in valued]
                trend_status = "INSUFFICIENT_DATA"
                is_fresh = latest_at >= now - timedelta(seconds=freshness_seconds)
                slope = None
                if len(valued) >= min_samples:
                    slope = _linear_slope(trend_points)
                    if slope is not None:
                        trend_status = (
                            "INCREASING"
                            if slope > 1e-9
                            else "DECREASING"
                            if slope < -1e-9
                            else "FLAT"
                        )
                threshold = 90.0 if metric in {"disk_percent", "memory_percent"} else None
                hours_to_threshold = None
                if (
                    is_fresh
                    and threshold is not None
                    and slope is not None
                    and slope > 0
                    and float(latest) < threshold
                ):
                    candidate = (threshold - float(latest)) / slope
                    if 0 < candidate <= 24 * 365:
                        hours_to_threshold = candidate
                if not is_fresh:
                    trend_status = "STALE"
                trend = session.scalar(
                    select(TrendEstimate).where(
                        TrendEstimate.target_type == target_type,
                        TrendEstimate.target_id == target_id,
                        TrendEstimate.metric == metric,
                        TrendEstimate.source == source,
                        TrendEstimate.scope == scope,
                    )
                )
                values = {
                    "target_name": name,
                    "algorithm_version": ALGORITHM_VERSION,
                    "computed_at": now,
                    "window_start": window_start,
                    "window_end": latest_at,
                    "sample_count": len(valued),
                    "current_value": float(latest),
                    "slope_per_hour": slope,
                    "threshold_value": threshold,
                    "hours_to_threshold": hours_to_threshold,
                    "status": "FORECAST_AVAILABLE"
                    if hours_to_threshold is not None
                    else trend_status,
                    "quality": "STALE"
                    if not is_fresh
                    else "OBSERVED"
                    if len(valued) >= min_samples
                    else "LOW_SAMPLE_COUNT",
                }
                if trend is None:
                    session.add(
                        TrendEstimate(
                            target_type=target_type,
                            target_id=target_id,
                            metric=metric,
                            source=source,
                            scope=scope,
                            **values,
                        )
                    )
                else:
                    for field, value in values.items():
                        setattr(trend, field, value)
                baseline_candidates = []
                for hours in (short_baseline_hours, baseline_hours):
                    selected = [
                        (at, float(value))
                        for at, _, value in valued[:-1]
                        if at >= latest_at - timedelta(hours=hours)
                    ]
                    if len(selected) >= min_samples:
                        score = _robust_score(float(latest), [value for _, value in selected])
                        if score:
                            baseline_candidates.append((score, hours, selected))
                best = max(baseline_candidates, key=lambda item: item[0][2], default=None)
                score = best[0] if best else None
                dedupe = _dedupe(target_type, target_id, metric, source, scope)
                existing = session.scalar(
                    select(AnomalyEvent).where(AnomalyEvent.dedupe_key == dedupe)
                )
                if is_fresh and score and score[2] >= 3.5:
                    center, _scale, deviation = score
                    if existing:
                        existing.last_seen_at = latest_at
                        existing.value = float(latest)
                        existing.baseline = center
                        existing.scale = _scale
                        existing.deviation_score = deviation
                        existing.sample_count = len(best[2])
                        existing.baseline_hours = best[1]
                        existing.window_start = best[2][0][0]
                        existing.window_end = latest_at
                        existing.related_observation_id = observation_id
                        existing.quality = "OBSERVED"
                        if existing.state == "RESOLVED":
                            existing.state = "OPEN"
                            existing.first_seen_at = latest_at
                            existing.resolved_at = None
                        elif existing.state == "OPEN":
                            existing.state = "ONGOING"
                    else:
                        session.add(
                            AnomalyEvent(
                                dedupe_key=dedupe,
                                target_type=target_type,
                                target_id=target_id,
                                target_name=name,
                                metric=metric,
                                source=source,
                                scope=scope,
                                state="OPEN",
                                severity="WARNING",
                                algorithm="MAD",
                                algorithm_version=ALGORITHM_VERSION,
                                baseline_hours=best[1],
                                first_seen_at=latest_at,
                                last_seen_at=latest_at,
                                value=float(latest),
                                baseline=center,
                                scale=_scale,
                                deviation_score=deviation,
                                sample_count=len(best[2]),
                                window_start=best[2][0][0],
                                window_end=latest_at,
                                quality="OBSERVED",
                                related_observation_id=observation_id,
                            )
                        )
                    anomaly_count += 1
                elif (
                    score is not None
                    and score[2] < 3.5
                    and existing
                    and existing.state in {"OPEN", "ONGOING"}
                    and latest_at >= now - timedelta(seconds=freshness_seconds)
                ):
                    existing.state = "RESOLVED"
                    existing.resolved_at = latest_at
        run.completed_at = now
        run.status = "SUCCESS"
        run.sample_count = sample_count
        run.anomaly_count = anomaly_count
        _aggregate_trends(
            session,
            host_id=host_id,
            now=now,
            baseline_hours=baseline_hours,
            min_samples=min_samples,
            freshness_seconds=freshness_seconds,
        )
        cutoff = now - timedelta(days=retention_days)
        old_trends = select(TrendEstimate.id).where(TrendEstimate.computed_at < cutoff).limit(500)
        old_resolved = (
            select(AnomalyEvent.id)
            .where(AnomalyEvent.state == "RESOLVED", AnomalyEvent.resolved_at < cutoff)
            .limit(500)
        )
        old_runs = select(AnalysisRun.id).where(AnalysisRun.completed_at < cutoff).limit(500)
        session.execute(delete(TrendEstimate).where(TrendEstimate.id.in_(old_trends)))
        session.execute(delete(AnomalyEvent).where(AnomalyEvent.id.in_(old_resolved)))
        session.execute(delete(AnalysisRun).where(AnalysisRun.id.in_(old_runs)))
        session.commit()
        return {
            "id": run.id,
            "status": run.status,
            "sample_count": sample_count,
            "anomaly_count": anomaly_count,
            "completed_at": now,
        }


def incident_summary(session: Session, *, since: datetime) -> dict:
    incidents = session.scalars(select(Incident).where(Incident.first_seen_at >= since)).all()
    resolved = [item for item in incidents if item.status == "RESOLVED" and item.resolved_at]
    durations = [(item.resolved_at - item.first_seen_at).total_seconds() for item in resolved]
    actions = session.scalars(
        select(ActionRequest).where(ActionRequest.requested_at >= since)
    ).all()
    verified = [item for item in actions if item.verification_state == "SUCCEEDED"]
    return {
        "window_start": since,
        "incident_count": len(incidents),
        "open_count": sum(item.status != "RESOLVED" for item in incidents),
        "resolved_count": len(resolved),
        "mean_resolution_seconds": sum(durations) / len(durations) if durations else None,
        "repeated_target_count": len(
            {
                key
                for key in {i.target_key for i in incidents}
                if sum(x.target_key == key for x in incidents) > 1
            }
        ),
        "action_count": len(actions),
        "verified_recovery_count": len(verified),
        "execution_success_count": sum(item.execution_result == "SUCCESS" for item in actions),
    }
