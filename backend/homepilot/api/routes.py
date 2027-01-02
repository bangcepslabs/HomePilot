import json
import logging
import os
import stat
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from statistics import fmean
from urllib.parse import urlsplit
from uuid import uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from homepilot import __version__
from homepilot.api.schemas import (
    AdminResponse,
    AggregateHistoryPoint,
    AggregateHistoryResponse,
    AutomationQueuesResponse,
    AutomationQueueStatus,
    BackupAutomationStatusResponse,
    BackupRunSummary,
    CollectorState,
    CurrentMetricsResponse,
    DatabaseCapacityState,
    HealthResponse,
    HistoryPoint,
    HistoryResponse,
    HostInfoResponse,
    LoginRequest,
    OperationsReportRunSummary,
    OperationsReportStatusResponse,
    PasswordConfirmRequest,
    SystemStatusResponse,
    WorkerHealthHistoryEntry,
    WorkerHealthHistoryResponse,
    WorkerHealthTrendResponse,
)
from homepilot.collectors.base import MetricSnapshot
from homepilot.core.auth import (
    clear_login_failures,
    create_session,
    get_session,
    record_login_failure,
    require_admin,
    revoke_session,
    token_digest,
    verify_password,
)
from homepilot.db.database import database_capacity_state as get_database_capacity_state
from homepilot.db.database import sqlite_file_sizes
from homepilot.db.models import (
    ActionRequest,
    Admin,
    AIAnalysisJob,
    AuthSession,
    Host,
    HostMetric,
    HostMetricAggregate,
    LoginThrottle,
    NotificationDelivery,
    utc_now,
)
from homepilot.services.alerting import MAX_DELIVERY_ATTEMPTS
from homepilot.services.worker_heartbeat import worker_status_projection
from homepilot.services.worker_monitor import read_worker_health_history, read_worker_health_trend

logger = logging.getLogger(__name__)
public_router = APIRouter()
api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_admin)])


def _read_backup_automation_summary(path) -> BackupAutomationStatusResponse:
    if path is None:
        return BackupAutomationStatusResponse(
            configured=False,
            status="NOT_CONFIGURED",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
            age_seconds=None,
            history=[],
        )
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 16_384:
                raise ValueError("invalid automation status file")
            payload = json.loads(stream.read(4097))
    except FileNotFoundError:
        return BackupAutomationStatusResponse(
            configured=True,
            status="NO_RECORDED_RUN",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
            age_seconds=None,
            history=[],
        )
    except (OSError, ValueError, json.JSONDecodeError):
        return BackupAutomationStatusResponse(
            configured=True,
            status="STATUS_INVALID",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
            age_seconds=None,
            history=[],
        )

    def parse_time(value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("invalid timestamp")
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError("timestamp must include a timezone")
        return parsed.astimezone(UTC)

    def parse_run(value):
        if not isinstance(value, dict):
            raise ValueError("invalid run")
        run_status = value.get("status")
        if run_status not in {"RUNNING", "SUCCEEDED", "FAILED", "SKIPPED_LOCKED"}:
            raise ValueError("invalid status")
        size = value.get("backup_size_bytes")
        if size is not None and (not isinstance(size, int) or isinstance(size, bool) or size < 0):
            raise ValueError("invalid size")
        started = parse_time(value.get("started_at_utc"))
        finished = parse_time(value.get("finished_at_utc"))
        if run_status == "RUNNING" and (started is None or finished is not None):
            raise ValueError("invalid running state")
        if run_status != "RUNNING" and (started is None or finished is None):
            raise ValueError("terminal run requires start and finish timestamps")
        if started is not None and finished is not None and finished < started:
            raise ValueError("run finished before it started")
        if run_status == "SUCCEEDED" and (started is None or finished is None or size is None):
            raise ValueError("invalid successful state")
        return BackupRunSummary(
            status=run_status,
            started_at_utc=started,
            finished_at_utc=finished,
            backup_size_bytes=size,
        )

    try:
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("unsupported schema")
        latest = parse_run(payload)
        raw_history = payload.get("history", [])
        if not isinstance(raw_history, list) or len(raw_history) > 30:
            raise ValueError("invalid history")
        history = [parse_run(item) for item in raw_history]
    except (TypeError, ValueError, OverflowError):
        return BackupAutomationStatusResponse(
            configured=True,
            status="STATUS_INVALID",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
            age_seconds=None,
            history=[],
        )
    now = datetime.now(UTC)
    reference = latest.finished_at_utc or latest.started_at_utc
    age_seconds = max(0, int((now - reference).total_seconds())) if reference else None
    status_value = latest.status
    if status_value == "SUCCEEDED" and age_seconds is not None and age_seconds > 36 * 60 * 60:
        status_value = "STALE"
    if status_value == "RUNNING" and age_seconds is not None and age_seconds > 2 * 60 * 60:
        status_value = "STALE"
    return BackupAutomationStatusResponse(
        configured=True,
        status=status_value,
        started_at_utc=latest.started_at_utc,
        finished_at_utc=latest.finished_at_utc,
        backup_size_bytes=latest.backup_size_bytes,
        age_seconds=age_seconds,
        history=history,
        restore_verification=_read_restore_verification(path),
    )


def _read_restore_verification(backup_summary_path) -> BackupRunSummary | None:
    if backup_summary_path is None:
        return None
    path = os.fspath(backup_summary_path)
    status_path = os.path.join(os.path.dirname(path), "restore-verification.json")
    try:
        descriptor = os.open(status_path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 4096:
                raise ValueError("invalid restore status file")
            payload = json.loads(stream.read(16_385))
    except FileNotFoundError:
        return BackupRunSummary(
            status="NO_RECORDED_RUN",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
        )
    except (OSError, ValueError, json.JSONDecodeError):
        return BackupRunSummary(
            status="STATUS_INVALID",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
        )

    try:
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("unsupported restore status schema")
        status_value = payload.get("status")
        if status_value not in {"RUNNING", "SUCCEEDED", "FAILED"}:
            raise ValueError("invalid restore status")
        raw_size = payload.get("backup_size_bytes")
        if raw_size is not None and (
            not isinstance(raw_size, int) or isinstance(raw_size, bool) or raw_size < 0
        ):
            raise ValueError("invalid restore backup size")
        started_raw = payload.get("started_at_utc")
        finished_raw = payload.get("finished_at_utc")
        started = _parse_status_time(started_raw)
        finished = _parse_status_time(finished_raw)
        if status_value == "RUNNING" and (started is None or finished is not None):
            raise ValueError("invalid running restore state")
        if status_value == "SUCCEEDED" and (
            started is None or finished is None or raw_size is None
        ):
            raise ValueError("invalid successful restore state")
        if status_value == "FAILED" and started is None:
            raise ValueError("invalid failed restore state")
        now = datetime.now(UTC)
        reference = finished or started
        if status_value == "SUCCEEDED" and reference and now - reference > timedelta(days=14):
            status_value = "STALE"
        if status_value == "RUNNING" and reference and now - reference > timedelta(hours=3):
            status_value = "STALE"
        return BackupRunSummary(
            status=status_value,
            started_at_utc=started,
            finished_at_utc=finished,
            backup_size_bytes=raw_size,
        )
    except (TypeError, ValueError, OverflowError):
        return BackupRunSummary(
            status="STATUS_INVALID",
            started_at_utc=None,
            finished_at_utc=None,
            backup_size_bytes=None,
        )


def _read_operations_report_status(path) -> OperationsReportStatusResponse:
    if path is None:
        return OperationsReportStatusResponse(
            configured=False,
            status="NOT_CONFIGURED",
            started_at_utc=None,
            finished_at_utc=None,
            age_seconds=None,
            report_size_bytes=None,
            history=[],
        )
    try:
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(descriptor, "rb") as stream:
            metadata = os.fstat(stream.fileno())
            if not stat.S_ISREG(metadata.st_mode) or metadata.st_size > 16_384:
                raise ValueError("invalid operations report status file")
            payload = json.loads(stream.read(16_385))
    except FileNotFoundError:
        status_value = "NO_RECORDED_RUN"
        payload = None
    except (OSError, ValueError, json.JSONDecodeError):
        status_value = "STATUS_INVALID"
        payload = None
    if payload is None:
        return OperationsReportStatusResponse(
            configured=True,
            status=status_value,
            started_at_utc=None,
            finished_at_utc=None,
            age_seconds=None,
            report_size_bytes=None,
            history=[],
        )
    try:
        if not isinstance(payload, dict) or payload.get("schema_version") != 1:
            raise ValueError("unsupported operations report status schema")
        status_value = payload.get("status")
        if status_value not in {"RUNNING", "SUCCEEDED", "FAILED"}:
            raise ValueError("invalid operations report status")
        started = _parse_status_time(payload.get("started_at_utc"))
        finished = _parse_status_time(payload.get("finished_at_utc"))
        raw_size = payload.get("report_size_bytes")
        if raw_size is not None and (
            not isinstance(raw_size, int) or isinstance(raw_size, bool) or raw_size < 0
        ):
            raise ValueError("invalid operations report size")
        raw_history = payload.get("history", [])
        if not isinstance(raw_history, list) or len(raw_history) > 30:
            raise ValueError("invalid operations report history")
        history: list[OperationsReportRunSummary] = []
        for run in raw_history:
            if not isinstance(run, dict) or set(run) != {
                "status",
                "started_at_utc",
                "finished_at_utc",
                "report_size_bytes",
            }:
                raise ValueError("invalid operations report history entry")
            run_status = run["status"]
            run_started = _parse_status_time(run["started_at_utc"])
            run_finished = _parse_status_time(run["finished_at_utc"])
            run_size = run["report_size_bytes"]
            if (
                run_status not in {"SUCCEEDED", "FAILED"}
                or run_started is None
                or run_finished is None
                or (run_size is not None and (
                    not isinstance(run_size, int)
                    or isinstance(run_size, bool)
                    or run_size < 0
                ))
                or (run_status == "SUCCEEDED" and run_size is None)
                or (run_status == "FAILED" and run_size is not None)
            ):
                raise ValueError("invalid operations report history entry")
            history.append(
                OperationsReportRunSummary(
                    status=run_status,
                    started_at_utc=run_started,
                    finished_at_utc=run_finished,
                    report_size_bytes=run_size,
                )
            )
        if status_value == "RUNNING" and (started is None or finished is not None):
            raise ValueError("invalid running report status")
        if status_value == "SUCCEEDED" and (
            started is None or finished is None or raw_size is None
        ):
            raise ValueError("invalid successful report status")
        if status_value == "FAILED" and started is None:
            raise ValueError("invalid failed report status")
        now = datetime.now(UTC)
        reference = finished or started
        age = max(0, int((now - reference).total_seconds())) if reference else None
        if status_value == "SUCCEEDED" and age is not None and age > 36 * 60 * 60:
            status_value = "STALE"
        elif status_value == "RUNNING" and age is not None and age > 2 * 60 * 60:
            status_value = "STALE"
        return OperationsReportStatusResponse(
            configured=True,
            status=status_value,
            started_at_utc=started,
            finished_at_utc=finished,
            age_seconds=age,
            report_size_bytes=raw_size,
            history=history,
        )
    except (TypeError, ValueError, OverflowError):
        return OperationsReportStatusResponse(
            configured=True,
            status="STATUS_INVALID",
            started_at_utc=None,
            finished_at_utc=None,
            age_seconds=None,
            report_size_bytes=None,
            history=[],
        )


def _parse_status_time(value) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("invalid timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return parsed.astimezone(UTC)


def _local_time(request: Request, value: datetime | None) -> datetime | None:
    if value is None:
        return None
    try:
        zone = ZoneInfo(request.app.state.settings.display_timezone)
    except ZoneInfoNotFoundError:
        zone = UTC
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(zone)


def _require_same_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    host = request.headers.get("host")
    parsed = urlsplit(origin or "")
    if (
        not origin
        or not host
        or parsed.scheme not in {"http", "https"}
        or parsed.netloc.casefold() != host.casefold()
    ):
        raise HTTPException(status_code=403, detail="Request origin is not allowed")


@public_router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@public_router.get("/ready", response_model=HealthResponse)
def ready(request: Request) -> HealthResponse:
    app = request.app
    ready_state = (
        app.state.database_ready
        and app.state.collector_task is not None
        and not app.state.collector_task.done()
    )
    if not ready_state:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Not ready")
    return HealthResponse(status="ready")


@public_router.post("/api/v1/auth/login", response_model=AdminResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> AdminResponse:
    _require_same_origin(request)
    username = payload.username.strip()[:128]
    now = utc_now()
    throttle = session.get(LoginThrottle, username.casefold())
    if throttle is not None and throttle.locked_until is not None and throttle.locked_until > now:
        retry_after = str(max(1, int((throttle.locked_until - now).total_seconds())))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Login temporarily unavailable",
            headers={"Retry-After": retry_after},
        )
    admin = session.scalar(select(Admin).where(Admin.username == username, Admin.enabled.is_(True)))
    if admin is None or not verify_password(admin.password_hash, payload.password):
        wait_seconds = record_login_failure(request, session, username)
        if wait_seconds:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Login temporarily unavailable",
                headers={"Retry-After": str(wait_seconds)},
            )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    clear_login_failures(session, username)
    token = create_session(session, admin, request.app.state.settings.session_ttl_hours)
    settings = request.app.state.settings
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=settings.session_ttl_hours * 3600,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite="strict",
        path="/",
    )
    return AdminResponse(username=admin.username)


@public_router.get("/api/v1/auth/me", response_model=AdminResponse)
def whoami(admin: Admin = Depends(require_admin)) -> AdminResponse:
    return AdminResponse(username=admin.username)


@public_router.post("/api/v1/auth/reauth", response_model=AdminResponse)
def reauthenticate(
    payload: PasswordConfirmRequest,
    request: Request,
    session: Session = Depends(get_session),
    admin: Admin = Depends(require_admin),
) -> AdminResponse:
    _require_same_origin(request)
    if not verify_password(admin.password_hash, payload.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    token = request.cookies.get(request.app.state.settings.session_cookie_name)
    row = session.get(AuthSession, token_digest(token or ""))
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required"
        )
    row.last_reauthenticated_at = utc_now()
    session.commit()
    return AdminResponse(username=admin.username)


@public_router.post("/api/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request, response: Response, session: Session = Depends(get_session)
) -> Response:
    _require_same_origin(request)
    settings = request.app.state.settings
    revoke_session(session, request.cookies.get(settings.session_cookie_name))
    response.delete_cookie(
        settings.session_cookie_name,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="strict",
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@api_router.get("/system/status", response_model=SystemStatusResponse)
def system_status(request: Request) -> SystemStatusResponse:
    app = request.app
    latest: MetricSnapshot | None = app.state.latest_snapshot
    if not app.state.settings.metrics_enabled:
        collector_state = CollectorState.DISABLED
    elif app.state.settings.collection_mode.value == "HOST_AGENT":
        agent_state = getattr(app.state, "host_agent_state", "NOT_CONFIGURED")
        collector_state = (
            CollectorState.RUNNING
            if agent_state == "CONNECTED"
            else CollectorState.DEGRADED
            if agent_state == "STALE"
            else CollectorState.NOT_CONFIGURED
        )
    elif latest is None:
        collector_state = CollectorState.WARMING_UP
    elif app.state.consecutive_failures:
        collector_state = CollectorState.DEGRADED
    else:
        collector_state = CollectorState.RUNNING
    started = app.state.started_at
    database_size, database_wal_size = sqlite_file_sizes(app.state.settings.database_url)
    database_total_size = database_size + database_wal_size
    database_capacity = get_database_capacity_state(
        database_total_size,
        app.state.settings.database_size_warning_bytes,
        app.state.settings.database_size_critical_bytes,
    )

    worker_projection = worker_status_projection(app)

    return SystemStatusResponse(
        version=app.state.settings.version or __version__,
        environment=app.state.settings.environment.value,
        started_at_utc=started,
        started_at_local=_local_time(request, started),
        uptime_seconds=max(0.0, time.monotonic() - app.state.started_monotonic),
        collector_state=collector_state,
        collection_mode=app.state.settings.collection_mode.value,
        last_success_at_utc=latest.measured_at if latest else None,
        consecutive_failures=app.state.consecutive_failures,
        database_size_bytes=database_size,
        database_wal_size_bytes=database_wal_size,
        database_capacity_state=DatabaseCapacityState(database_capacity),
        database_capacity_limit_bytes=app.state.settings.database_size_critical_bytes,
        host_agent_status=(
            getattr(app.state, "host_agent_state", "NOT_CONFIGURED")
            if app.state.settings.host_agent_enabled
            else "NOT_CONFIGURED"
        ),
        docker_collector_status=(
            getattr(app.state, "docker_collector_status", "CONFIGURED_UNVERIFIED")
            if app.state.settings.docker_collector_url
            else "NOT_CONFIGURED"
        ),
        executor_status=(
            "DISABLED_AUTHORIZATION_REQUIRED"
            if app.state.settings.recovery_executor_mode.value == "DISABLED"
            else "TEST_ONLY"
        ),
        ai_provider_status=(
            "DISABLED" if not app.state.settings.ai_codex_enabled else "ENABLED_UNVERIFIED"
        ),
        external_notifications_status=(
            "DISABLED"
            if not app.state.settings.external_notifications_enabled
            else "ENABLED_UNVERIFIED"
        ),
        background_worker_status={
            name: projection[0] for name, projection in worker_projection.items()
        },
        background_worker_last_heartbeat_at_utc={
            name: projection[1] for name, projection in worker_projection.items()
        },
    )


@api_router.get("/automation/backup", response_model=BackupAutomationStatusResponse)
def backup_automation_status(request: Request) -> BackupAutomationStatusResponse:
    return _read_backup_automation_summary(request.app.state.settings.backup_automation_status_file)


@api_router.get("/automation/report", response_model=OperationsReportStatusResponse)
def operations_report_status(request: Request) -> OperationsReportStatusResponse:
    return _read_operations_report_status(
        request.app.state.settings.operations_report_status_file
    )


@api_router.get("/automation/queues", response_model=AutomationQueuesResponse)
def automation_queue_status(request: Request) -> AutomationQueuesResponse:
    """Expose bounded queue aggregates without target, payload, or credential data."""
    now = datetime.now(UTC)
    session_factory = request.app.state.session_factory
    queue_specs = (
        ("recovery", ActionRequest, ActionRequest.status == "QUEUED", ActionRequest.requested_at),
        (
            "notifications",
            NotificationDelivery,
            NotificationDelivery.status.in_(("PENDING", "FAILED"))
            & (NotificationDelivery.attempts < MAX_DELIVERY_ATTEMPTS),
            NotificationDelivery.created_at,
        ),
        ("ai_analysis", AIAnalysisJob, AIAnalysisJob.status == "PENDING", AIAnalysisJob.created_at),
    )
    items: list[AutomationQueueStatus] = []
    with session_factory() as session:
        for name, model, pending_filter, created_column in queue_specs:
            count, oldest = session.execute(
                select(func.count(model.id), func.min(created_column)).where(pending_filter)
            ).one()
            age = None if oldest is None else max(0, int((now - oldest).total_seconds()))
            items.append(
                AutomationQueueStatus(
                    queue=name,
                    pending_count=count,
                    oldest_pending_age_seconds=age,
                )
            )
    return AutomationQueuesResponse(observed_at_utc=now, items=items)


@api_router.get("/automation/workers/history", response_model=WorkerHealthHistoryResponse)
def worker_health_history(
    request: Request,
    hours: int = Query(default=24, ge=1, le=168),
) -> WorkerHealthHistoryResponse:
    now = datetime.now(UTC)
    since = now - timedelta(hours=hours)
    rows = read_worker_health_history(request.app.state.session_factory, since=since, limit=10_000)
    truncated = len(rows) > 10_000
    rows = rows[:10_000]
    return WorkerHealthHistoryResponse(
        from_utc=since,
        to_utc=now,
        sample_interval_seconds=request.app.state.settings.worker_health_sample_interval_seconds,
        truncated=truncated,
        items=[
            WorkerHealthHistoryEntry(
                worker_name=row.worker_name,
                status=row.status,
                sampled_at_utc=row.sampled_at,
                heartbeat_at_utc=row.heartbeat_at,
            )
            for row in rows
        ],
    )


@api_router.get("/automation/workers/trend", response_model=WorkerHealthTrendResponse)
def worker_health_trend(
    request: Request,
    days: int = Query(default=30, ge=1, le=30),
) -> WorkerHealthTrendResponse:
    settings = request.app.state.settings
    if days > settings.worker_health_retention_days:
        raise HTTPException(
            status_code=422,
            detail="requested range exceeds worker history retention",
        )
    now = datetime.now(UTC)
    since = now - timedelta(days=days)
    rows, source_sample_count, truncated = read_worker_health_trend(
        request.app.state.session_factory,
        since=since,
        until=now,
        bucket_count=48,
    )
    return WorkerHealthTrendResponse(
        from_utc=since,
        to_utc=now,
        sample_interval_seconds=settings.worker_health_sample_interval_seconds,
        bucket_interval_seconds=max(1, int((now - since).total_seconds() / 48)),
        source_sample_count=source_sample_count,
        truncated=truncated,
        items=[
            WorkerHealthHistoryEntry(
                worker_name=name,
                status=worker_status,
                sampled_at_utc=sampled_at,
                heartbeat_at_utc=heartbeat_at,
            )
            for name, worker_status, sampled_at, heartbeat_at in rows
        ],
    )


@api_router.get("/host/info", response_model=HostInfoResponse)
def host_info(request: Request) -> HostInfoResponse:
    latest: MetricSnapshot | None = request.app.state.latest_snapshot
    if latest is None:
        raise HTTPException(status_code=503, detail="Host observation is not available")
    return HostInfoResponse(
        host_id=latest.host_id,
        host_name=latest.host_name,
        host_name_reason=latest.host_name_reason,
        operating_system=latest.os_name,
        kernel_version=latest.kernel_version,
        cpu_model=latest.cpu_model,
        logical_cores=latest.logical_cores,
        physical_cores=latest.physical_cores,
        memory_total_bytes=latest.memory_total_bytes,
        boot_time_utc=latest.boot_time,
        collection_mode=latest.collection_mode.value,
        observed_scope=latest.host_scope,
        quality=latest.quality.value,
        unsupported=latest.unsupported,
    )


@api_router.get("/host/metrics/current", response_model=CurrentMetricsResponse)
def current_metrics(request: Request) -> CurrentMetricsResponse:
    app = request.app
    snapshot: MetricSnapshot | None = app.state.latest_snapshot
    now = utc_now()
    freshness = "UNKNOWN"
    if snapshot is not None:
        age_seconds = (now - snapshot.measured_at).total_seconds()
        freshness = (
            "FRESH"
            if age_seconds
            <= (
                app.state.settings.host_agent_max_age_seconds
                if snapshot.collection_mode.value == "HOST_AGENT"
                else app.state.settings.collection_interval_seconds * 2
            )
            else "STALE"
        )
    empty = {
        "host_id": app.state.settings.observed_host_id,
        "measured_at_utc": None,
        "measured_at_local": None,
        "freshness": freshness,
        "collection_mode": app.state.settings.collection_mode.value,
        "observed_scope": "unknown",
        "collection_state": (
            CollectorState.DEGRADED if app.state.consecutive_failures else CollectorState.WARMING_UP
        ),
        "quality": "UNAVAILABLE",
        "quality_reason": (
            "collection attempts have failed"
            if app.state.consecutive_failures
            else "no measurement has been collected"
        ),
        "cpu_percent": None,
        "cpu_per_core_percent": [],
        "cpu_load_average": [],
        "memory_total_bytes": None,
        "memory_available_bytes": None,
        "memory_used_bytes": None,
        "memory_percent": None,
        "swap_total_bytes": None,
        "swap_used_bytes": None,
        "swap_percent": None,
        "disk_total_bytes": None,
        "disk_used_bytes": None,
        "disk_free_bytes": None,
        "disk_percent": None,
        "disk_read_bytes": None,
        "disk_write_bytes": None,
        "network_bytes_sent": None,
        "network_bytes_received": None,
        "uptime_seconds": None,
        "temperatures_celsius": {},
        "unsupported": {
            "all": (
                "collection attempts have failed"
                if app.state.consecutive_failures
                else "no measurement has been collected"
            )
        },
    }
    if snapshot is None:
        return CurrentMetricsResponse(**empty)
    if snapshot.collection_mode.value == "HOST_AGENT":
        state = (
            CollectorState.DEGRADED
            if freshness == "STALE"
            else CollectorState.RUNNING
            if getattr(app.state, "host_agent_state", "NOT_CONFIGURED") == "CONNECTED"
            else CollectorState.NOT_CONFIGURED
        )
    else:
        state = (
            CollectorState.DEGRADED if app.state.consecutive_failures else CollectorState.RUNNING
        )
    return CurrentMetricsResponse(
        host_id=snapshot.host_id,
        measured_at_utc=snapshot.measured_at,
        measured_at_local=_local_time(request, snapshot.measured_at),
        freshness=freshness,
        collection_mode=snapshot.collection_mode.value,
        observed_scope=snapshot.host_scope,
        collection_state=state,
        quality=snapshot.quality.value,
        quality_reason=snapshot.quality_reason,
        cpu_percent=snapshot.cpu_percent,
        cpu_per_core_percent=snapshot.cpu_per_core_percent,
        cpu_load_average=snapshot.cpu_load_average,
        memory_total_bytes=snapshot.memory_total_bytes,
        memory_available_bytes=snapshot.memory_available_bytes,
        memory_used_bytes=snapshot.memory_used_bytes,
        memory_percent=snapshot.memory_percent,
        swap_total_bytes=snapshot.swap_total_bytes,
        swap_used_bytes=snapshot.swap_used_bytes,
        swap_percent=snapshot.swap_percent,
        disk_total_bytes=snapshot.disk_total_bytes,
        disk_used_bytes=snapshot.disk_used_bytes,
        disk_free_bytes=snapshot.disk_free_bytes,
        disk_percent=snapshot.disk_percent,
        disk_read_bytes=snapshot.disk_read_bytes,
        disk_write_bytes=snapshot.disk_write_bytes,
        network_bytes_sent=snapshot.network_bytes_sent,
        network_bytes_received=snapshot.network_bytes_received,
        uptime_seconds=snapshot.uptime_seconds,
        temperatures_celsius=snapshot.temperatures_celsius,
        unsupported=snapshot.unsupported,
    )


@api_router.get("/host/metrics/history", response_model=HistoryResponse)
def metrics_history(
    request: Request,
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    limit: int = Query(default=500, ge=1, le=1000),
    bucket_seconds: int | None = Query(default=None, ge=60, le=3600),
    session: Session = Depends(get_session),
) -> HistoryResponse:
    settings = request.app.state.settings
    end_at = _as_utc(end) if end else utc_now()
    start_at = _as_utc(start) if start else end_at - timedelta(hours=settings.history_default_hours)
    if start_at >= end_at:
        raise HTTPException(status_code=422, detail="start must be earlier than end")
    if end_at - start_at > timedelta(days=settings.history_retention_days):
        raise HTTPException(status_code=422, detail="time range exceeds retention period")
    query = (
        select(HostMetric)
        .where(
            HostMetric.host_id == settings.observed_host_id,
            HostMetric.measured_at >= start_at,
            HostMetric.measured_at <= end_at,
        )
        .order_by(HostMetric.measured_at.asc())
        .limit(min(limit, settings.history_max_rows) + 1)
    )
    rows = list(session.scalars(query))
    truncated = len(rows) > min(limit, settings.history_max_rows)
    rows = rows[: min(limit, settings.history_max_rows)]
    groups: dict[datetime, list[HostMetric]] = defaultdict(list)
    for row in rows:
        key = _bucket(row.measured_at, bucket_seconds) if bucket_seconds else row.measured_at
        groups[key].append(row)
    points = [_history_point(request, key, group) for key, group in groups.items()]
    return HistoryResponse(
        host_id=settings.observed_host_id,
        start_utc=start_at,
        end_utc=end_at,
        bucket_seconds=bucket_seconds,
        points=points,
        truncated=truncated,
    )


@api_router.get("/host/metrics/aggregates", response_model=AggregateHistoryResponse)
def metric_aggregates(
    request: Request,
    start: datetime | None = Query(default=None),
    end: datetime | None = Query(default=None),
    resolution: str = Query(default="auto", pattern=r"^(auto|5m|1h|1d)$"),
    limit: int = Query(default=1000, ge=1, le=5000),
    session: Session = Depends(get_session),
) -> AggregateHistoryResponse:
    settings = request.app.state.settings
    end_at = _as_utc(end) if end else utc_now()
    start_at = _as_utc(start) if start else end_at - timedelta(days=1)
    if start_at >= end_at:
        raise HTTPException(status_code=422, detail="start must be earlier than end")
    span = end_at - start_at
    if resolution == "auto":
        resolution = (
            "5m"
            if span <= timedelta(days=settings.aggregate_5m_retention_days)
            else ("1h" if span <= timedelta(days=settings.aggregate_1h_retention_days) else "1d")
        )
    retention = {
        "5m": settings.aggregate_5m_retention_days,
        "1h": settings.aggregate_1h_retention_days,
        "1d": settings.aggregate_1d_retention_days,
    }[resolution]
    if span > timedelta(days=retention):
        raise HTTPException(status_code=422, detail="time range exceeds aggregate retention")
    query = (
        select(HostMetricAggregate)
        .where(
            HostMetricAggregate.host_id == settings.observed_host_id,
            HostMetricAggregate.resolution == resolution,
            HostMetricAggregate.bucket_start >= start_at,
            HostMetricAggregate.bucket_start <= end_at,
        )
        .order_by(HostMetricAggregate.bucket_start.asc())
        .limit(limit + 1)
    )
    rows = list(session.scalars(query))
    truncated = len(rows) > limit
    rows = rows[:limit]
    items = [
        AggregateHistoryPoint(
            measured_at_utc=row.bucket_start,
            measured_at_local=_local_time(request, row.bucket_start),
            resolution=row.resolution,
            observed_samples=row.observed_samples,
            expected_samples=row.expected_samples,
            missing_samples=row.missing_samples,
            quality=row.quality,
            cpu_avg=row.cpu_avg,
            cpu_min=row.cpu_min,
            cpu_max=row.cpu_max,
            memory_avg_bytes=row.memory_avg_bytes,
            memory_min_bytes=row.memory_min_bytes,
            memory_max_bytes=row.memory_max_bytes,
            swap_avg_bytes=row.swap_avg_bytes,
            swap_min_bytes=row.swap_min_bytes,
            swap_max_bytes=row.swap_max_bytes,
            disk_avg_bytes=row.disk_avg_bytes,
            disk_min_bytes=row.disk_min_bytes,
            disk_max_bytes=row.disk_max_bytes,
            network_sent_delta_bytes=row.network_sent_delta_bytes,
            network_received_delta_bytes=row.network_received_delta_bytes,
            counter_valid_samples=row.counter_valid_samples,
            counter_reset_count=row.counter_reset_count,
        )
        for row in rows
    ]
    return AggregateHistoryResponse(
        host_id=settings.observed_host_id,
        start_utc=start_at,
        end_utc=end_at,
        resolution=resolution,
        total=len(rows),
        items=items,
        truncated=truncated,
    )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _bucket(value: datetime, seconds: int) -> datetime:
    value = _as_utc(value)
    epoch = int(value.timestamp())
    return datetime.fromtimestamp(epoch - epoch % seconds, UTC)


def _mean(rows: list[HostMetric], attribute: str) -> float | None:
    values = [value for row in rows if (value := getattr(row, attribute)) is not None]
    return fmean(values) if values else None


def _history_point(request: Request, bucket: datetime, rows: list[HostMetric]) -> HistoryPoint:
    latest = rows[-1]
    return HistoryPoint(
        measured_at_utc=bucket,
        measured_at_local=_local_time(request, bucket),
        samples=len(rows),
        collection_mode=latest.collection_mode,
        observed_scope=latest.host_scope,
        quality=latest.quality,
        cpu_percent=_mean(rows, "cpu_percent"),
        memory_used_bytes=_mean(rows, "memory_used_bytes"),
        memory_percent=_mean(rows, "memory_percent"),
        swap_used_bytes=_mean(rows, "swap_used_bytes"),
        swap_percent=_mean(rows, "swap_percent"),
        disk_used_bytes=_mean(rows, "disk_used_bytes"),
        disk_percent=_mean(rows, "disk_percent"),
        network_bytes_sent=latest.network_bytes_sent,
        network_bytes_received=latest.network_bytes_received,
        uptime_seconds=latest.uptime_seconds,
    )


def persist_snapshot(session_factory, snapshot: MetricSnapshot) -> None:
    with session_factory() as session:
        host = session.get(Host, snapshot.host_id)
        now = utc_now()
        if host is None:
            host = Host(id=snapshot.host_id, first_seen_at=now, last_seen_at=now)
            session.add(host)
        host.last_seen_at = now
        host.host_name = snapshot.host_name
        host.operating_system = snapshot.os_name
        host.kernel_version = snapshot.kernel_version
        host.cpu_model = snapshot.cpu_model
        host.logical_cores = snapshot.logical_cores
        host.physical_cores = snapshot.physical_cores
        host.memory_total_bytes = snapshot.memory_total_bytes
        host.boot_time = snapshot.boot_time
        host.collection_mode = snapshot.collection_mode.value
        host.host_scope = snapshot.host_scope
        session.add(
            HostMetric(
                id=snapshot.observation_id or str(uuid4()),
                host_id=snapshot.host_id,
                measured_at=snapshot.measured_at,
                collection_mode=snapshot.collection_mode.value,
                host_scope=snapshot.host_scope,
                collection_status="SUCCESS",
                quality=snapshot.quality.value,
                quality_reason=snapshot.quality_reason,
                cpu_percent=snapshot.cpu_percent,
                cpu_per_core_percent=snapshot.cpu_per_core_percent,
                cpu_load_average=snapshot.cpu_load_average,
                memory_total_bytes=snapshot.memory_total_bytes,
                memory_available_bytes=snapshot.memory_available_bytes,
                memory_used_bytes=snapshot.memory_used_bytes,
                memory_percent=snapshot.memory_percent,
                swap_total_bytes=snapshot.swap_total_bytes,
                swap_used_bytes=snapshot.swap_used_bytes,
                swap_percent=snapshot.swap_percent,
                disk_total_bytes=snapshot.disk_total_bytes,
                disk_used_bytes=snapshot.disk_used_bytes,
                disk_free_bytes=snapshot.disk_free_bytes,
                disk_percent=snapshot.disk_percent,
                disk_read_bytes=snapshot.disk_read_bytes,
                disk_write_bytes=snapshot.disk_write_bytes,
                network_bytes_sent=snapshot.network_bytes_sent,
                network_bytes_received=snapshot.network_bytes_received,
                uptime_seconds=snapshot.uptime_seconds,
                temperatures_celsius=snapshot.temperatures_celsius,
                unsupported=snapshot.unsupported,
                agent_id=snapshot.agent_id,
                agent_version=snapshot.agent_version,
                agent_sequence=snapshot.agent_sequence,
            )
        )
        session.execute(delete(AuthSession).where(AuthSession.expires_at < now))
        session.commit()
