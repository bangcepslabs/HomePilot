import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete, select

from homepilot.core.config import Settings
from homepilot.db.models import (
    HealthCheckHistory,
    Service,
    ServiceEvent,
    ServiceObservation,
    utc_now,
)
from homepilot.services.adapters import AdapterObservation, MockAdapter
from homepilot.services.healthcheck import check_http
from homepilot.services.integrations import build_adapter
from homepilot.services.recovery import service_target_snapshot
from homepilot.services.worker_heartbeat import touch_worker_heartbeat

logger = logging.getLogger(__name__)


async def observe_service(service: Service, settings: Settings) -> AdapterObservation:
    if not service.enabled:
        return AdapterObservation(source="NONE", quality="UNOBSERVED")
    if service.adapter_type == "HTTP" or service.adapter_type in {
        "BLOGPILOT",
        "PUBLICHUB",
        "IMMICH",
    }:
        if service.adapter_type != "HTTP":
            adapter = build_adapter(service.adapter_type, settings)
            if adapter is not None:
                return await adapter.observe(service)
        return await check_http(service, settings.health_allowed_targets)
    if service.adapter_type == "MOCK":
        return await MockAdapter().observe(service)
    if service.adapter_type == "DOCKER":
        return AdapterObservation(
            source="UNAVAILABLE", quality="NOT_CONFIGURED", error_type="collector_not_configured"
        )
    return AdapterObservation(
        source="UNAVAILABLE", quality="NOT_CONFIGURED", error_type="adapter_not_configured"
    )


def _health_transition(
    current: str, result: AdapterObservation, service: Service, successes: int, failures: int
) -> tuple[str, int, int]:
    if result.success is True:
        successes += 1
        failures = 0
        if successes >= service.recovery_threshold:
            current = "HEALTHY"
        elif current in {"UNKNOWN", "STALE"}:
            current = "DEGRADED"
    elif result.success is False:
        failures += 1
        successes = 0
        if failures >= service.failure_threshold:
            current = (
                "OFFLINE"
                if result.error_type
                in {"connection_error", "dns_error", "timeout", "metadata_target_forbidden"}
                else "UNHEALTHY"
            )
        elif current in {"UNKNOWN", "STALE"}:
            current = "DEGRADED"
        elif current == "HEALTHY":
            current = "DEGRADED"
    return current, successes, failures


def _event_type(previous: str, current: str, failed: bool) -> str | None:
    if previous == current:
        return None
    if failed and current not in {"UNKNOWN", "DEGRADED"}:
        return "SERVICE_OFFLINE" if current == "OFFLINE" else "HEALTH_CHANGED"
    if current == "HEALTHY" and previous in {"OFFLINE", "UNHEALTHY", "DEGRADED"}:
        return "SERVICE_RECOVERED"
    if current == "HEALTHY":
        return "SERVICE_ONLINE"
    return "HEALTH_CHANGED"


def persist_observation(
    session_factory,
    service_id: str,
    result: AdapterObservation,
    *,
    collection_started_at=None,
    target_snapshot: str | None = None,
) -> None:
    now = utc_now()
    with session_factory.begin() as session:
        service = session.get(Service, service_id)
        if service is None:
            return
        previous = session.scalar(
            select(ServiceObservation)
            .where(ServiceObservation.service_id == service_id)
            .order_by(ServiceObservation.observed_at.desc())
            .limit(1)
        )
        previous_health = previous.health_state if previous else "UNKNOWN"
        successes = previous.consecutive_successes if previous else 0
        failures = previous.consecutive_failures if previous else 0
        health, successes, failures = _health_transition(
            previous_health, result, service, successes, failures
        )
        last_success = previous.last_success_at if previous else None
        last_failure = previous.last_failure_at if previous else None
        if result.success is True:
            last_success = now
        elif result.success is False:
            last_failure = now
        observation = ServiceObservation(
            service_id=service.id,
            observed_at=now,
            collection_started_at=collection_started_at,
            target_snapshot=target_snapshot or service_target_snapshot(service),
            adapter_version=result.adapter_version,
            connection_state=result.connection_state,
            execution_state=result.execution_state,
            health_state=health,
            database_state=result.database_state,
            service_version=result.service_version,
            uptime_seconds=result.uptime_seconds,
            capabilities=list(result.capabilities),
            unresolved_event_count=result.unresolved_event_count,
            last_job_success_at=result.last_job_success_at,
            last_job_failure_at=result.last_job_failure_at,
            task_state=result.task_state,
            task_name=result.task_name,
            task_started_at=result.task_started_at,
            task_completed_at=result.task_completed_at,
            error_type=result.error_type,
            source=result.source,
            quality=result.quality,
            http_status=result.http_status,
            response_ms=result.response_ms,
            consecutive_successes=successes,
            consecutive_failures=failures,
            last_success_at=last_success,
            last_failure_at=last_failure,
        )
        session.add(observation)
        service.last_observed_at = now
        if result.success is not None:
            session.add(
                HealthCheckHistory(
                    service_id=service.id,
                    checked_at=now,
                    result=health,
                    http_status=result.http_status,
                    response_ms=result.response_ms,
                    error_type=result.error_type,
                    consecutive_successes=successes,
                    consecutive_failures=failures,
                )
            )
        event_type = _event_type(previous_health, health, result.success is False)
        if event_type:
            session.add(
                ServiceEvent(
                    service_id=service.id,
                    event_type=event_type,
                    previous_state=previous_health,
                    new_state=health,
                    occurred_at=now,
                    source=result.source,
                    error_type=result.error_type,
                )
            )
        if result.success is False and failures == 1:
            session.add(
                ServiceEvent(
                    service_id=service.id,
                    event_type="HEALTH_CHECK_FAILED",
                    previous_state=previous_health,
                    new_state=health,
                    occurred_at=now,
                    source=result.source,
                    error_type=result.error_type,
                )
            )
        stale_event = session.scalar(
            select(ServiceEvent)
            .where(
                ServiceEvent.service_id == service.id,
                ServiceEvent.event_type == "DATA_STALE",
                ServiceEvent.occurred_at > (previous.observed_at if previous else now),
            )
            .order_by(ServiceEvent.occurred_at.desc())
            .limit(1)
        )
        if stale_event:
            session.add(
                ServiceEvent(
                    service_id=service.id,
                    event_type="SERVICE_RECOVERED",
                    previous_state="STALE",
                    new_state=health,
                    occurred_at=now,
                    source=result.source,
                    error_type=result.error_type,
                )
            )


def _next_due(service: Service, latest: ServiceObservation | None) -> bool:
    return (
        latest is None
        or (utc_now() - latest.observed_at).total_seconds() >= service.check_interval_seconds
    )


async def service_monitor_loop(app) -> None:
    settings = app.state.settings
    semaphore = asyncio.Semaphore(settings.health_max_concurrency)
    last_cleanup = utc_now()
    while True:
        touch_worker_heartbeat(app, "service_monitor")
        try:
            if not app.state.database_ready:
                await asyncio.sleep(1)
                continue
            with app.state.session_factory() as session:
                services = list(session.scalars(select(Service).where(Service.enabled.is_(True))))
                latest = {
                    service.id: session.scalar(
                        select(ServiceObservation)
                        .where(ServiceObservation.service_id == service.id)
                        .order_by(ServiceObservation.observed_at.desc())
                        .limit(1)
                    )
                    for service in services
                }
                due = [service for service in services if _next_due(service, latest[service.id])]

            async def run_one(service):
                async with semaphore:
                    collection_started_at = utc_now()
                    target_snapshot = service_target_snapshot(service)
                    try:
                        result = await observe_service(service, settings)
                        await asyncio.to_thread(
                            persist_observation,
                            app.state.session_factory,
                            service.id,
                            result,
                            collection_started_at=collection_started_at,
                            target_snapshot=target_snapshot,
                        )
                    except asyncio.CancelledError:
                        raise
                    except Exception as exc:
                        logger.warning(
                            "service observation failed",
                            extra={"service_id": service.id, "error_type": type(exc).__name__},
                        )
                        result = AdapterObservation(
                            source=service.adapter_type,
                            error_type=type(exc).__name__,
                            success=False,
                        )
                        await asyncio.to_thread(
                            persist_observation,
                            app.state.session_factory,
                            service.id,
                            result,
                            collection_started_at=collection_started_at,
                            target_snapshot=target_snapshot,
                        )

            if due:
                await asyncio.gather(*(run_one(service) for service in due))
            await asyncio.to_thread(detect_stale_services, app.state.session_factory)
            now = utc_now()
            if (now - last_cleanup) >= timedelta(hours=1):
                await asyncio.to_thread(
                    cleanup_service_history, app.state.session_factory, settings
                )
                last_cleanup = now
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("service monitor loop failed", extra={"error_type": type(exc).__name__})
        await asyncio.sleep(1)


def detect_stale_services(session_factory) -> int:
    now = utc_now()
    count = 0
    with session_factory.begin() as session:
        services = list(session.scalars(select(Service).where(Service.enabled.is_(True))))
        for service in services:
            latest = session.scalar(
                select(ServiceObservation)
                .where(ServiceObservation.service_id == service.id)
                .order_by(ServiceObservation.observed_at.desc())
                .limit(1)
            )
            if latest is None or (now - latest.observed_at).total_seconds() <= max(
                60, service.check_interval_seconds * 3
            ):
                continue
            stale_after = session.scalar(
                select(ServiceEvent.id)
                .where(
                    ServiceEvent.service_id == service.id,
                    ServiceEvent.event_type == "DATA_STALE",
                    ServiceEvent.occurred_at > latest.observed_at,
                )
                .limit(1)
            )
            if not stale_after:
                session.add(
                    ServiceEvent(
                        service_id=service.id,
                        event_type="DATA_STALE",
                        previous_state=latest.health_state,
                        new_state="STALE",
                        occurred_at=now,
                        source="SERVICE_MONITOR",
                    )
                )
                count += 1
    return count


def cleanup_service_history(session_factory, settings: Settings) -> None:
    now = utc_now()
    with session_factory.begin() as session:
        _delete_batched(
            session,
            HealthCheckHistory,
            HealthCheckHistory.id,
            HealthCheckHistory.checked_at
            < now - timedelta(days=settings.service_history_retention_days),
        )
        _delete_batched(
            session,
            ServiceEvent,
            ServiceEvent.id,
            ServiceEvent.occurred_at < now - timedelta(days=settings.event_retention_days),
        )
        cutoff = now - timedelta(days=settings.service_history_retention_days)
        services = session.scalars(select(Service.id))
        for service_id in services:
            while True:
                latest_ids = (
                    select(ServiceObservation.id)
                    .where(ServiceObservation.service_id == service_id)
                    .order_by(ServiceObservation.observed_at.desc())
                    .limit(1)
                )
                older_ids = (
                    select(ServiceObservation.id)
                    .where(
                        ServiceObservation.service_id == service_id,
                        ServiceObservation.observed_at < cutoff,
                        ServiceObservation.id.not_in(latest_ids),
                    )
                    .limit(500)
                )
                deleted = session.execute(
                    delete(ServiceObservation).where(ServiceObservation.id.in_(older_ids))
                ).rowcount
                if not deleted:
                    break


def _delete_batched(session, model, primary_key, predicate, batch_size: int = 500) -> int:
    total = 0
    while True:
        ids = select(primary_key).where(predicate).limit(batch_size)
        deleted = session.execute(delete(model).where(primary_key.in_(ids))).rowcount or 0
        total += deleted
        if deleted < batch_size:
            return total
