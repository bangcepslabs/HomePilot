import asyncio
import logging
import time
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from homepilot import __version__
from homepilot.api.ai_routes import router as ai_router
from homepilot.api.alert_routes import router as alert_router
from homepilot.api.analysis_routes import router as analysis_router
from homepilot.api.host_agent_routes import router as host_agent_router
from homepilot.api.recovery_routes import router as recovery_router
from homepilot.api.routes import api_router, persist_snapshot, public_router
from homepilot.api.service_routes import router as service_router
from homepilot.collectors.host import HostMetricsCollector
from homepilot.core.config import Settings, get_settings
from homepilot.core.logging import configure_logging
from homepilot.db.database import (
    check_database,
    make_engine,
    make_session_factory,
    prepare_sqlite_directory,
)
from homepilot.db.models import AnalysisRun, Base
from homepilot.services.aggregation import aggregate_host_metrics
from homepilot.services.ai_analysis import ai_worker_loop, mark_interrupted_ai_jobs_unknown
from homepilot.services.alerting import (
    alert_loop,
    ensure_default_channels,
    ensure_default_rules,
    recover_inflight_deliveries,
)
from homepilot.services.analysis import run_analysis
from homepilot.services.engine import service_monitor_loop
from homepilot.services.recovery import mark_interrupted_actions_unknown
from homepilot.services.recovery_worker import recovery_worker_loop
from homepilot.services.worker_heartbeat import (
    sleep_with_worker_heartbeat,
    touch_worker_heartbeat,
)
from homepilot.services.worker_monitor import worker_health_monitor_loop

logger = logging.getLogger("homepilot")


class HostAgentBodyLimitMiddleware:
    """Bound the only unauthenticated-style machine ingestion request body."""

    def __init__(self, app, max_bytes: int = 65_536) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope.get("type") != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != "/internal/v1/host-agent/observations"
        ):
            await self.app(scope, receive, send)
            return
        headers = {key.lower(): value for key, value in scope.get("headers", [])}
        raw_length = headers.get(b"content-length")
        if raw_length:
            try:
                if int(raw_length) > self.max_bytes:
                    await self._too_large(send)
                    return
            except ValueError:
                await self._too_large(send)
                return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                await self._too_large(send)
                return
            if not message.get("more_body", False):
                break
        sent = False

        async def replay_receive():
            nonlocal sent
            if sent:
                return {"type": "http.request", "body": b"", "more_body": False}
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay_receive, send)

    async def _too_large(self, send) -> None:
        body = b'{"error":{"code":"request_too_large","message":"Request body too large"}}'
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


async def analysis_loop(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    app.state.analysis_status = {
        "state": "WARMING_UP",
        "last_success_at": None,
        "last_error_type": None,
    }
    while True:
        touch_worker_heartbeat(app, "statistical_analysis")
        started = time.monotonic()
        if settings.analysis_enabled and app.state.database_ready:
            try:
                result = await asyncio.to_thread(
                    run_analysis,
                    app.state.session_factory,
                    min_samples=settings.analysis_min_samples,
                    short_baseline_hours=settings.analysis_short_baseline_hours,
                    baseline_hours=settings.analysis_baseline_hours,
                    host_id=settings.observed_host_id,
                    retention_days=settings.analysis_retention_days,
                    freshness_seconds=settings.analysis_interval_seconds * 2,
                )
                app.state.analysis_status = {
                    "state": result["status"],
                    "last_success_at": result["completed_at"],
                    "last_error_type": None,
                }
            except Exception as exc:
                failed_at = datetime.now(UTC)
                with app.state.session_factory.begin() as session:
                    session.add(
                        AnalysisRun(
                            started_at=failed_at,
                            completed_at=failed_at,
                            status="FAILED",
                            algorithm_version="stat-v1",
                            baseline_hours=settings.analysis_baseline_hours,
                            error_code=type(exc).__name__[:64],
                        )
                    )
                app.state.analysis_status = {
                    "state": "FAILED",
                    "last_success_at": app.state.analysis_status.get("last_success_at"),
                    "last_error_type": type(exc).__name__,
                }
                logger.error("analysis run failed", extra={"error_type": type(exc).__name__})
        else:
            app.state.analysis_status = {
                "state": "DISABLED" if not settings.analysis_enabled else "NOT_READY",
                "last_success_at": None,
                "last_error_type": None,
            }
        delay = max(0.0, settings.analysis_interval_seconds - (time.monotonic() - started))
        await sleep_with_worker_heartbeat(app, "statistical_analysis", delay)


async def _collect_loop(app: FastAPI) -> None:
    settings: Settings = app.state.settings
    collector: HostMetricsCollector = app.state.collector
    if not settings.metrics_enabled:
        while True:
            touch_worker_heartbeat(app, "host_metrics_collector")
            await sleep_with_worker_heartbeat(app, "host_metrics_collector", 60)
    last_persist = 0.0
    last_cleanup = 0.0
    while True:
        touch_worker_heartbeat(app, "host_metrics_collector")
        loop_started = time.monotonic()
        if settings.collection_mode.value == "HOST_AGENT":
            latest = app.state.latest_snapshot
            if latest is None:
                app.state.host_agent_state = (
                    "DISCONNECTED" if settings.host_agent_enabled else "NOT_CONFIGURED"
                )
            elif (
                datetime.now(UTC) - latest.measured_at
            ).total_seconds() > settings.host_agent_max_age_seconds:
                app.state.host_agent_state = "STALE"
                app.state.consecutive_failures = 1
            else:
                app.state.host_agent_state = "CONNECTED"
                app.state.consecutive_failures = 0
            await asyncio.sleep(min(settings.collection_interval_seconds, 5.0))
            continue
        try:
            snapshot = await asyncio.to_thread(collector.collect_once)
            app.state.latest_snapshot = snapshot
            app.state.last_collection_error_type = None
            app.state.consecutive_failures = 0
            app.state.last_success_at = snapshot.measured_at
            if (
                loop_started - last_persist >= settings.history_interval_seconds
                or last_persist == 0
            ):
                try:
                    await asyncio.to_thread(
                        persist_snapshot,
                        app.state.session_factory,
                        snapshot,
                    )
                    last_persist = loop_started
                except Exception as exc:
                    app.state.storage_error_type = type(exc).__name__
                    logger.error(
                        "metric persistence failed", extra={"error_type": type(exc).__name__}
                    )
            if loop_started - last_cleanup >= 300:
                try:
                    await asyncio.to_thread(_cleanup_expired, app)
                    last_cleanup = loop_started
                except Exception as exc:
                    logger.error(
                        "retention cleanup failed", extra={"error_type": type(exc).__name__}
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            app.state.consecutive_failures += 1
            app.state.last_collection_error_type = type(exc).__name__
            logger.error(
                "host collection failed; retry scheduled",
                extra={"error_type": type(exc).__name__},
            )
        delay = max(0.0, settings.collection_interval_seconds - (time.monotonic() - loop_started))
        await sleep_with_worker_heartbeat(app, "host_metrics_collector", delay)


def _cleanup_expired(app: FastAPI) -> None:
    from datetime import timedelta

    from sqlalchemy import and_

    from homepilot.db.models import (
        AIProviderSettings,
        AIReport,
        AuthSession,
        HostMetric,
        HostMetricAggregate,
        Incident,
        Notification,
        NotificationDelivery,
        utc_now,
    )

    settings = app.state.settings
    now = utc_now()
    aggregate_host_metrics(app.state.session_factory, settings, now)
    cutoff = now - timedelta(days=settings.history_retention_days)
    with app.state.session_factory.begin() as session:
        _delete_batched(session, HostMetric, HostMetric.id, HostMetric.measured_at < cutoff)
        _delete_batched(
            session,
            AuthSession,
            AuthSession.token_hash,
            AuthSession.expires_at < utc_now(),
        )
        _delete_batched(
            session,
            NotificationDelivery,
            NotificationDelivery.id,
            NotificationDelivery.created_at
            < now - timedelta(days=settings.delivery_retention_days),
        )
        _delete_batched(
            session,
            Notification,
            Notification.id,
            Notification.created_at < now - timedelta(days=settings.notification_retention_days),
        )
        _delete_batched(
            session,
            Incident,
            Incident.id,
            and_(
                Incident.status == "RESOLVED",
                Incident.resolved_at
                < now - timedelta(days=settings.resolved_incident_retention_days),
            ),
        )
        provider_config = session.get(AIProviderSettings, "default")
        report_retention_days = provider_config.report_retention_days if provider_config else 365
        _delete_batched(
            session,
            AIReport,
            AIReport.id,
            AIReport.generated_at < now - timedelta(days=report_retention_days),
        )
        aggregate_keys = (
            HostMetricAggregate.host_id,
            HostMetricAggregate.resolution,
            HostMetricAggregate.bucket_start,
        )
        for resolution, retention_days in (
            ("5m", settings.aggregate_5m_retention_days),
            ("1h", settings.aggregate_1h_retention_days),
            ("1d", settings.aggregate_1d_retention_days),
        ):
            predicate = (
                HostMetricAggregate.resolution == resolution,
                HostMetricAggregate.bucket_start < now - timedelta(days=retention_days),
            )
            _delete_batched(session, HostMetricAggregate, aggregate_keys, predicate)


def _delete_batched(session, model, primary_key, predicate, batch_size: int = 500) -> int:
    from sqlalchemy import delete, select, tuple_

    total = 0
    while True:
        if isinstance(primary_key, tuple):
            ids = select(*primary_key).where(*predicate).limit(batch_size)
            condition = tuple_(*primary_key).in_(ids)
        else:
            ids = select(primary_key).where(predicate).limit(batch_size)
            condition = primary_key.in_(ids)
        deleted = session.execute(delete(model).where(condition)).rowcount or 0
        total += deleted
        if deleted < batch_size:
            return total


def create_app(settings: Settings | None = None, *, initialize_schema: bool = False) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()
    engine = make_engine(settings)
    session_factory = make_session_factory(engine)
    collector = HostMetricsCollector(settings.collection_mode, settings.observed_host_id)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.started_at = datetime.now(UTC)
        app.state.started_monotonic = time.monotonic()
        app.state.latest_snapshot = None
        app.state.host_agent_state = "NOT_CONFIGURED"
        app.state.last_success_at = None
        app.state.consecutive_failures = 0
        app.state.last_collection_error_type = None
        app.state.storage_error_type = None
        app.state.database_ready = False
        app.state.worker_heartbeats = {}
        app.state.service_monitor_task = None
        app.state.alert_task = None
        app.state.recovery_worker_task = None
        app.state.analysis_task = None
        try:
            prepare_sqlite_directory(settings.database_url)
            if initialize_schema:
                await asyncio.to_thread(Base.metadata.create_all, engine)
            app.state.database_ready = await asyncio.to_thread(check_database, engine)
            if app.state.database_ready:
                await asyncio.to_thread(ensure_default_channels, session_factory)
                await asyncio.to_thread(ensure_default_rules, session_factory)
                await asyncio.to_thread(recover_inflight_deliveries, session_factory)
                await asyncio.to_thread(mark_interrupted_actions_unknown, session_factory)
                await asyncio.to_thread(mark_interrupted_ai_jobs_unknown, session_factory)
        except Exception as exc:
            logger.error("database initialization failed", extra={"error_type": type(exc).__name__})
        collector.prime()
        app.state.service_monitor_task = asyncio.create_task(
            service_monitor_loop(app), name="service-monitor"
        )
        app.state.alert_task = asyncio.create_task(alert_loop(app), name="alert-engine")
        if settings.environment.value == "test" and settings.recovery_executor_mode.value in {
            "MOCK",
            "LOOPBACK_FIXTURE",
        }:
            app.state.recovery_worker_task = asyncio.create_task(
                recovery_worker_loop(app), name="recovery-worker"
            )
        app.state.collector_task = asyncio.create_task(
            _collect_loop(app), name="host-metrics-collector"
        )
        app.state.analysis_task = asyncio.create_task(
            analysis_loop(app), name="statistical-analysis"
        )
        app.state.ai_task = asyncio.create_task(ai_worker_loop(app), name="ai-analysis-worker")
        app.state.worker_health_monitor_task = asyncio.create_task(
            worker_health_monitor_loop(app), name="worker-health-monitor"
        )
        try:
            yield
        finally:
            app.state.collector_task.cancel()
            try:
                await app.state.collector_task
            except asyncio.CancelledError:
                pass
            if app.state.service_monitor_task is not None:
                app.state.service_monitor_task.cancel()
                try:
                    await app.state.service_monitor_task
                except asyncio.CancelledError:
                    pass
            if app.state.alert_task is not None:
                app.state.alert_task.cancel()
                try:
                    await app.state.alert_task
                except asyncio.CancelledError:
                    pass
            if app.state.recovery_worker_task is not None:
                app.state.recovery_worker_task.cancel()
                try:
                    await app.state.recovery_worker_task
                except asyncio.CancelledError:
                    pass
            if app.state.analysis_task is not None:
                app.state.analysis_task.cancel()
                try:
                    await app.state.analysis_task
                except asyncio.CancelledError:
                    pass
            if app.state.ai_task is not None:
                app.state.ai_task.cancel()
                try:
                    await app.state.ai_task
                except asyncio.CancelledError:
                    pass
            app.state.worker_health_monitor_task.cancel()
            try:
                await app.state.worker_health_monitor_task
            except asyncio.CancelledError:
                pass
            await asyncio.to_thread(engine.dispose)

    app = FastAPI(
        title=settings.app_name,
        version=settings.version or __version__,
        docs_url="/docs" if settings.environment.value != "production" else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.environment.value != "production" else None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.collector = collector
    app.add_middleware(HostAgentBodyLimitMiddleware)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=settings.allowed_hosts
        + (["testserver"] if settings.environment.value != "production" else []),
    )

    @app.middleware("http")
    async def request_logging(request: Request, call_next):
        request_id = uuid.uuid4().hex
        started = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            logger.error(
                "request failed",
                extra={
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "error_type": type(exc).__name__,
                },
            )
            raise
        response.headers["X-Request-ID"] = request_id
        if settings.environment.value == "production":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
                "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
            )
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["Permissions-Policy"] = "camera=(), geolocation=(), microphone=()"
            if settings.hsts_enabled and request.url.scheme == "https":
                response.headers["Strict-Transport-Security"] = "max-age=31536000"
        logger.info(
            "request completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": round((time.monotonic() - started) * 1000, 2),
            },
        )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, _exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "invalid_request", "message": "Request validation failed"}},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error(_request: Request, exc: StarletteHTTPException):
        message = str(exc.detail) if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": {"code": "http_error", "message": message}},
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error(_request: Request, exc: Exception):
        logger.error("unhandled application error", extra={"error_type": type(exc).__name__})
        return JSONResponse(
            status_code=500,
            content={"error": {"code": "internal_error", "message": "Internal server error"}},
        )

    app.include_router(public_router)
    app.include_router(host_agent_router)
    app.include_router(api_router)
    app.include_router(service_router)
    app.include_router(alert_router)
    app.include_router(recovery_router)
    app.include_router(analysis_router)
    app.include_router(ai_router)

    # Serve the built SPA from the same origin in runtime images. In development,
    # Vite serves the frontend separately and proxies API requests to port 8094.
    static_root = Path(__file__).resolve().parents[2] / "frontend-dist"
    index_file = static_root / "index.html"
    if index_file.is_file():

        @app.get("/{frontend_path:path}", include_in_schema=False)
        async def frontend_files(frontend_path: str):
            reserved_paths = ("api/", "health", "ready", "docs", "openapi.json", "redoc")
            if frontend_path.startswith(reserved_paths):
                raise StarletteHTTPException(status_code=404, detail="Not found")
            requested = (static_root / frontend_path).resolve()
            try:
                requested.relative_to(static_root.resolve())
            except ValueError as exc:
                raise StarletteHTTPException(status_code=404, detail="Not found") from exc
            if frontend_path and requested.is_file():
                return FileResponse(requested)
            return FileResponse(index_file)

    return app


app = create_app()
