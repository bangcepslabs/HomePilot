from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from homepilot.core.auth import require_admin
from homepilot.db.models import AnalysisRun, AnomalyEvent, Incident, TrendEstimate
from homepilot.services.analysis import incident_summary

router = APIRouter(
    prefix="/api/v1/analysis", tags=["analysis"], dependencies=[Depends(require_admin)]
)


class AnalysisStatus(BaseModel):
    enabled: bool
    algorithm_version: str
    interval_seconds: int
    min_samples: int
    short_baseline_hours: int
    baseline_hours: int
    last_run: dict | None


def _session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


@router.get("/status", response_model=AnalysisStatus)
def status(request: Request, session: Session = Depends(_session)):
    settings = request.app.state.settings
    latest = session.scalar(select(AnalysisRun).order_by(desc(AnalysisRun.started_at)).limit(1))
    return AnalysisStatus(
        enabled=settings.analysis_enabled,
        algorithm_version=latest.algorithm_version if latest else "stat-v1",
        interval_seconds=settings.analysis_interval_seconds,
        min_samples=settings.analysis_min_samples,
        short_baseline_hours=settings.analysis_short_baseline_hours,
        baseline_hours=settings.analysis_baseline_hours,
        last_run=None
        if latest is None
        else {
            "id": latest.id,
            "status": latest.status,
            "started_at": latest.started_at,
            "completed_at": latest.completed_at,
            "sample_count": latest.sample_count,
            "anomaly_count": latest.anomaly_count,
            "error_code": latest.error_code,
        },
    )


@router.get("/runs")
def runs(
    session: Session = Depends(_session),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    total = session.scalar(select(func.count()).select_from(AnalysisRun)) or 0
    items = session.scalars(
        select(AnalysisRun).order_by(desc(AnalysisRun.started_at)).offset(offset).limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": item.id,
                "status": item.status,
                "algorithm_version": item.algorithm_version,
                "started_at": item.started_at,
                "completed_at": item.completed_at,
                "sample_count": item.sample_count,
                "anomaly_count": item.anomaly_count,
                "error_code": item.error_code,
            }
            for item in items
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/anomalies")
def anomalies(
    session: Session = Depends(_session),
    state: str | None = Query(None, pattern="^(OPEN|ONGOING|RESOLVED)$"),
    target_id: str | None = Query(None, max_length=128),
    metric: str | None = Query(None, max_length=48),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    query = select(AnomalyEvent)
    count_query = select(func.count()).select_from(AnomalyEvent)
    for condition in (
        AnomalyEvent.state == state if state else None,
        AnomalyEvent.target_id == target_id if target_id else None,
        AnomalyEvent.metric == metric if metric else None,
    ):
        if condition is not None:
            query = query.where(condition)
            count_query = count_query.where(condition)
    items = session.scalars(
        query.order_by(desc(AnomalyEvent.last_seen_at)).offset(offset).limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": item.id,
                "target_type": item.target_type,
                "target_id": item.target_id,
                "target_name": item.target_name,
                "metric": item.metric,
                "source": item.source,
                "scope": item.scope,
                "state": item.state,
                "severity": item.severity,
                "algorithm": item.algorithm,
                "algorithm_version": item.algorithm_version,
                "first_seen_at": item.first_seen_at,
                "last_seen_at": item.last_seen_at,
                "resolved_at": item.resolved_at,
                "value": item.value,
                "baseline": item.baseline,
                "scale": item.scale,
                "baseline_hours": item.baseline_hours,
                "deviation_score": item.deviation_score,
                "sample_count": item.sample_count,
                "window_start": item.window_start,
                "window_end": item.window_end,
                "quality": item.quality,
                "incident_id": item.incident_id,
            }
            for item in items
        ],
        "total": session.scalar(count_query) or 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/trends")
def trends(
    session: Session = Depends(_session),
    target_id: str | None = Query(None, max_length=128),
    metric: str | None = Query(None, max_length=48),
    limit: int = Query(50, ge=1, le=200),
):
    query = select(TrendEstimate)
    if target_id:
        query = query.where(TrendEstimate.target_id == target_id)
    if metric:
        query = query.where(TrendEstimate.metric == metric)
    items = session.scalars(query.order_by(desc(TrendEstimate.computed_at)).limit(limit)).all()
    return {
        "items": [
            {
                "target_type": item.target_type,
                "target_id": item.target_id,
                "target_name": item.target_name,
                "metric": item.metric,
                "source": item.source,
                "scope": item.scope,
                "computed_at": item.computed_at,
                "window_start": item.window_start,
                "window_end": item.window_end,
                "sample_count": item.sample_count,
                "current_value": item.current_value,
                "slope_per_hour": item.slope_per_hour,
                "threshold_value": item.threshold_value,
                "hours_to_threshold": item.hours_to_threshold,
                "status": item.status,
                "quality": item.quality,
            }
            for item in items
        ],
        "total": len(items),
    }


@router.get("/incidents")
def incidents(window_days: int = Query(30, ge=1, le=365), session: Session = Depends(_session)):
    return incident_summary(session, since=datetime.now(UTC) - timedelta(days=window_days))


@router.get("/correlations")
def correlations(
    start: datetime,
    end: datetime,
    session: Session = Depends(_session),
    window_minutes: int = Query(5, ge=1, le=60),
    limit: int = Query(100, ge=1, le=500),
):
    if (
        start.tzinfo is None
        or end.tzinfo is None
        or end <= start
        or end - start > timedelta(days=7)
    ):
        from fastapi import HTTPException

        raise HTTPException(
            status_code=422, detail="A valid UTC time range of at most 7 days is required"
        )
    incidents = session.scalars(
        select(Incident)
        .where(Incident.first_seen_at >= start, Incident.first_seen_at <= end)
        .order_by(Incident.first_seen_at)
        .limit(limit)
    ).all()
    # Co-occurrence is descriptive timing only; this endpoint does not infer causality.
    return {
        "interpretation": "TEMPORAL_COINCIDENCE_ONLY",
        "window_minutes": window_minutes,
        "items": [
            {
                "incident_id": item.id,
                "target_type": item.target_type,
                "target_id": item.target_id,
                "occurred_at": item.first_seen_at,
                "status": item.status,
                "severity": item.severity,
            }
            for item in incidents
        ],
    }
