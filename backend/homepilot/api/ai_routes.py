from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from homepilot.api.routes import _require_same_origin
from homepilot.core.auth import require_admin
from homepilot.db.models import (
    Admin,
    AIAnalysisJob,
    AIProviderSettings,
    AIReport,
    AIUsageRecord,
    AuditLog,
    utc_now,
)
from homepilot.services.ai_analysis import (
    AIProviderError,
    provider_status,
    request_job,
)

router = APIRouter(prefix="/api/v1/ai", tags=["ai-analysis"], dependencies=[Depends(require_admin)])


def _session(request: Request):
    with request.app.state.session_factory() as session:
        yield session


class AnalysisRequest(BaseModel):
    analysis_type: str = Field(
        pattern="^(ANOMALY_ANALYSIS|INCIDENT_ANALYSIS|DAILY_REPORT|WEEKLY_REPORT)$"
    )
    target_key: str = Field(default="system", pattern="^[A-Za-z0-9_.:-]{1,128}$")
    period_start: datetime
    period_end: datetime
    provider: str | None = Field(default=None, pattern="^(RULE|MOCK|CODEX_CLI)$")


class ProviderSettingsInput(BaseModel):
    provider: str = Field(pattern="^(RULE|MOCK|CODEX_CLI)$")
    automatic_enabled: bool = False
    daily_reports_enabled: bool = False
    daily_report_time: str = Field(default="08:00", pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    weekly_reports_enabled: bool = False
    weekly_report_weekday: int = Field(default=0, ge=0, le=6)
    weekly_report_time: str = Field(default="08:00", pattern="^([01][0-9]|2[0-3]):[0-5][0-9]$")
    report_retention_days: int = Field(default=365, ge=1, le=3650)


def _settings_response(row: AIProviderSettings | None, request: Request) -> dict:
    base = provider_status(request.app.state.settings)
    return {
        **base,
        "provider": row.provider if row else "RULE",
        "automatic_enabled": row.automatic_enabled if row else False,
        "daily_reports_enabled": row.daily_reports_enabled if row else False,
        "daily_report_time": row.daily_report_time if row else "08:00",
        "weekly_reports_enabled": row.weekly_reports_enabled if row else False,
        "weekly_report_weekday": row.weekly_report_weekday if row else 0,
        "weekly_report_time": row.weekly_report_time if row else "08:00",
        "report_retention_days": row.report_retention_days if row else 365,
    }


def _job(row: AIAnalysisJob) -> dict:
    return {
        "id": row.id,
        "analysis_type": row.analysis_type,
        "target_key": row.target_key,
        "provider": row.provider,
        "status": row.status,
        "created_at": row.created_at,
        "started_at": row.started_at,
        "completed_at": row.completed_at,
        "error_code": row.error_code,
        "result": row.result_json,
    }


@router.get("/provider")
def get_provider(request: Request, session: Session = Depends(_session)):
    row = session.get(AIProviderSettings, "default")
    return _settings_response(row, request)


@router.put("/provider")
def update_provider(
    payload: ProviderSettingsInput,
    request: Request,
    admin: Admin = Depends(require_admin),
    session: Session = Depends(_session),
):
    _require_same_origin(request)
    settings = request.app.state.settings
    if payload.provider == "MOCK" and settings.environment.value != "test":
        raise HTTPException(
            status_code=403, detail="Mock provider is available only in test environments"
        )
    if payload.provider == "CODEX_CLI" and (
        not settings.ai_codex_enabled or settings.environment.value == "production"
    ):
        raise HTTPException(status_code=409, detail="Codex CLI provider is disabled")
    row = session.get(AIProviderSettings, "default")
    if row is None:
        row = AIProviderSettings(id="default")
        session.add(row)
    for key, value in payload.model_dump().items():
        setattr(row, key, value)
    row.updated_at = utc_now()
    session.add(
        AuditLog(
            actor_admin_id=admin.id,
            action_type="AI_PROVIDER_SETTINGS",
            outcome="UPDATED",
            reason_code=f"provider:{payload.provider}",
        )
    )
    session.commit()
    session.refresh(row)
    return _settings_response(row, request)


@router.post("/jobs", status_code=202)
def create_job(payload: AnalysisRequest, request: Request):
    _require_same_origin(request)
    now = datetime.now(UTC)
    start = (
        payload.period_start
        if payload.period_start.tzinfo
        else payload.period_start.replace(tzinfo=UTC)
    )
    end = (
        payload.period_end if payload.period_end.tzinfo else payload.period_end.replace(tzinfo=UTC)
    )
    if start >= end or end > now + timedelta(minutes=1) or end - start > timedelta(days=30):
        raise HTTPException(status_code=422, detail="Invalid analysis period")
    try:
        factory = request.app.state.session_factory
        with factory() as session:
            config = session.get(AIProviderSettings, "default")
            selected = payload.provider or (
                config.provider if config else request.app.state.settings.ai_provider
            )
        if selected == "MOCK" and request.app.state.settings.environment.value != "test":
            raise HTTPException(
                status_code=403, detail="Mock provider is available only in test environments"
            )
        if selected == "CODEX_CLI" and not request.app.state.settings.ai_codex_enabled:
            raise HTTPException(status_code=409, detail="Codex CLI provider is disabled")
        job, deduplicated = request_job(
            factory,
            request.app.state.settings,
            payload.analysis_type,
            payload.target_key,
            start,
            end,
            selected,
        )
    except AIProviderError as exc:
        raise HTTPException(
            status_code=429 if exc.status == "RATE_LIMITED" else 409, detail=exc.code
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Invalid analysis request") from exc
    return {"job": _job(job), "deduplicated": deduplicated}


@router.post("/reports", status_code=202)
def create_report(payload: AnalysisRequest, request: Request):
    if payload.analysis_type not in {"DAILY_REPORT", "WEEKLY_REPORT"}:
        raise HTTPException(status_code=422, detail="Report type must be daily or weekly")
    return create_job(payload, request)


@router.get("/jobs")
def list_jobs(
    session: Session = Depends(_session),
    status: str | None = Query(None, max_length=24),
    analysis_type: str | None = Query(None, max_length=32),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(AIAnalysisJob)
    count = select(func.count()).select_from(AIAnalysisJob)
    if status:
        query, count = (
            query.where(AIAnalysisJob.status == status),
            count.where(AIAnalysisJob.status == status),
        )
    if analysis_type:
        query, count = (
            query.where(AIAnalysisJob.analysis_type == analysis_type),
            count.where(AIAnalysisJob.analysis_type == analysis_type),
        )
    rows = session.scalars(
        query.order_by(desc(AIAnalysisJob.created_at)).offset(offset).limit(limit)
    ).all()
    return {
        "items": [_job(row) for row in rows],
        "total": session.scalar(count) or 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/jobs/{job_id}")
def get_job(job_id: str, session: Session = Depends(_session)):
    row = session.get(AIAnalysisJob, job_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Analysis job not found")
    return _job(row)


@router.get("/reports")
def list_reports(
    session: Session = Depends(_session),
    report_type: str | None = Query(None, pattern="^(DAILY_REPORT|WEEKLY_REPORT)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    query = select(AIReport)
    count = select(func.count()).select_from(AIReport)
    if report_type:
        query, count = (
            query.where(AIReport.analysis_type == report_type),
            count.where(AIReport.analysis_type == report_type),
        )
    rows = session.scalars(
        query.order_by(desc(AIReport.generated_at)).offset(offset).limit(limit)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "job_id": row.job_id,
                "analysis_type": row.analysis_type,
                "provider": row.provider,
                "period_start": row.period_start,
                "period_end": row.period_end,
                "generated_at": row.generated_at,
                "content": row.content_json,
            }
            for row in rows
        ],
        "total": session.scalar(count) or 0,
        "limit": limit,
        "offset": offset,
    }


@router.get("/reports/{report_id}")
def get_report(report_id: str, session: Session = Depends(_session)):
    row = session.get(AIReport, report_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Report not found")
    return {
        "id": row.id,
        "job_id": row.job_id,
        "analysis_type": row.analysis_type,
        "provider": row.provider,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "generated_at": row.generated_at,
        "content": row.content_json,
    }


@router.get("/usage")
def usage(request: Request, session: Session = Depends(_session)):
    now = utc_now()
    from zoneinfo import ZoneInfo

    start = (
        now.astimezone(ZoneInfo(request.app.state.settings.ai_timezone))
        .replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(UTC)
    )
    used = (
        session.scalar(
            select(func.count()).select_from(AIUsageRecord).where(AIUsageRecord.created_at >= start)
        )
        or 0
    )
    return {
        "scope": "HomePilot-local-provider-calls",
        "provider_calls_today": used,
        "daily_limit": request.app.state.settings.ai_daily_call_limit,
        "timezone": request.app.state.settings.ai_timezone,
        "tokens": None,
        "cost": None,
    }
