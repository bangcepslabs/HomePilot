import json
import math
from datetime import UTC, datetime, timedelta
from urllib.error import URLError
from urllib.request import Request as URLRequest
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from homepilot.api.routes import _require_same_origin
from homepilot.api.service_schemas import (
    CharacterState,
    EventResponse,
    HealthHistoryItem,
    HealthState,
    ServiceCreate,
    ServiceDependencyGraphResponse,
    ServiceDependencyInput,
    ServiceDependencyResponse,
    ServiceList,
    ServicePatch,
    ServiceResponse,
)
from homepilot.core.auth import get_session, require_admin
from homepilot.core.config import Settings
from homepilot.db.models import (
    ActionRequest,
    AlertRule,
    HealthCheckHistory,
    HostMetric,
    HostMetricAggregate,
    RecoveryPolicy,
    RecoveryPolicyEvaluation,
    Service,
    ServiceDependency,
    ServiceEvent,
    ServiceObservation,
    utc_now,
)
from homepilot.services.dependencies import dependency_blockers, dependency_graph
from homepilot.services.healthcheck import HealthTargetError, validate_health_target

router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_admin)])

_DOCKER_PROJECTION_STRING_FIELDS = {
    "container_name",
    "image",
    "execution_state",
    "health_state",
    "metrics_state",
    "quality",
    "compose_project",
    "compose_service",
    "logical_service_id",
    "container_id",
    "source",
    "created_at",
    "started_at",
    "finished_at",
}
_DOCKER_PROJECTION_NUMBER_FIELDS = {
    "cpu_percent",
    "memory_usage_bytes",
    "memory_limit_bytes",
    "network_rx_bytes",
    "network_tx_bytes",
    "block_read_bytes",
    "block_write_bytes",
    "restart_count",
}


def _sanitize_docker_projection_item(item: dict) -> dict:
    """Pass only bounded scalar fields used by the UI; never forward raw inspect data."""
    projected: dict = {}
    for key in _DOCKER_PROJECTION_STRING_FIELDS:
        if key not in item:
            continue
        value = item[key]
        if value is not None and (not isinstance(value, str) or len(value) > 512):
            raise ValueError("invalid collector string field")
        projected[key] = value
    if "health_check_defined" in item:
        value = item["health_check_defined"]
        if not isinstance(value, bool):
            raise ValueError("invalid collector health check field")
        projected["health_check_defined"] = value
    for key in _DOCKER_PROJECTION_NUMBER_FIELDS:
        if key not in item:
            continue
        value = item[key]
        if value is None:
            projected[key] = None
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("invalid collector metric field")
        try:
            finite = math.isfinite(float(value))
        except OverflowError:
            finite = False
        if not finite or value < 0:
            raise ValueError("invalid collector metric field")
        projected[key] = value
    return projected


def _latest(session: Session, service_id: str) -> ServiceObservation | None:
    return session.scalar(
        select(ServiceObservation)
        .where(ServiceObservation.service_id == service_id)
        .order_by(ServiceObservation.observed_at.desc())
        .limit(1)
    )


def _project_health(service: Service, latest: ServiceObservation | None) -> HealthState:
    if not service.enabled or latest is None:
        return HealthState.UNKNOWN
    if (utc_now() - latest.observed_at).total_seconds() > max(
        60, service.check_interval_seconds * 3
    ):
        return HealthState.STALE
    return HealthState(latest.health_state)


def _serialize(service: Service, latest: ServiceObservation | None) -> ServiceResponse:
    data = {
        key: getattr(service, key)
        for key in (
            "id",
            "name",
            "service_type",
            "description",
            "host_id",
            "adapter_type",
            "target_url",
            "check_interval_seconds",
            "timeout_seconds",
            "failure_threshold",
            "recovery_threshold",
            "enabled",
            "registered_at",
            "modified_at",
            "last_observed_at",
        )
    }
    if latest:
        data.update(
            {
                key: getattr(latest, key)
                for key in (
                    "execution_state",
                    "health_state",
                    "task_state",
                    "task_name",
                    "task_started_at",
                    "task_completed_at",
                    "error_type",
                    "source",
                    "quality",
                    "http_status",
                    "response_ms",
                    "consecutive_successes",
                    "consecutive_failures",
                    "last_success_at",
                    "last_failure_at",
                    "adapter_version",
                    "connection_state",
                    "database_state",
                    "service_version",
                    "uptime_seconds",
                    "capabilities",
                    "unresolved_event_count",
                    "last_job_success_at",
                    "last_job_failure_at",
                )
            }
        )
    data["health_state"] = _project_health(service, latest)
    return ServiceResponse(**data)


def _validate_adapter(payload: ServiceCreate | Service, settings: Settings) -> None:
    adapter = payload.adapter_type
    if adapter in {"HTTP", "BLOGPILOT", "PUBLICHUB", "IMMICH"}:
        try:
            validate_health_target(payload.target_url, settings.health_allowed_targets)
        except HealthTargetError as exc:
            raise HTTPException(status_code=422, detail=f"Health target rejected: {exc}") from exc
    elif adapter == "DOCKER":
        if payload.service_type != "DOCKER":
            raise HTTPException(
                status_code=422, detail="DOCKER adapter requires DOCKER service type"
            )
    elif adapter == "MOCK":
        if payload.target_url:
            raise HTTPException(status_code=422, detail="MOCK adapter cannot set target_url")
    else:
        raise HTTPException(status_code=422, detail="Unsupported adapter")
    if adapter == "DOCKER" and payload.service_type != "DOCKER":
        raise HTTPException(
            status_code=422,
            detail="DOCKER adapter requires DOCKER service type",
        )
    if adapter == "HTTP" and payload.service_type not in {"HTTP", "APPLICATION"}:
        raise HTTPException(
            status_code=422, detail="HTTP adapter requires HTTP or APPLICATION service type"
        )
    if adapter in {"BLOGPILOT", "PUBLICHUB", "IMMICH"} and payload.service_type != "APPLICATION":
        raise HTTPException(
            status_code=422, detail="Application adapters require APPLICATION service type"
        )
    if adapter == "MOCK" and payload.service_type == "DOCKER":
        raise HTTPException(status_code=422, detail="Use Docker adapter for Docker service type")


@router.get("/services", response_model=ServiceList)
def list_services(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> ServiceList:
    total = session.scalar(select(func.count()).select_from(Service)) or 0
    rows = list(
        session.scalars(
            select(Service).order_by(Service.name, Service.id).offset(offset).limit(limit)
        )
    )
    return ServiceList(
        items=[_serialize(row, _latest(session, row.id)) for row in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/services/summary")
def services_summary(session: Session = Depends(get_session)) -> dict:
    rows = list(session.scalars(select(Service)))
    result = {
        state: 0 for state in ("UNKNOWN", "HEALTHY", "DEGRADED", "UNHEALTHY", "OFFLINE", "STALE")
    }
    enabled = 0
    for service in rows:
        enabled += int(service.enabled)
        latest = _latest(session, service.id)
        state = _project_health(service, latest).value
        result[state] += 1
    return {"total": len(rows), "enabled": enabled, "health": result}


@router.get("/services/dependency-graph", response_model=ServiceDependencyGraphResponse)
def service_dependency_graph(
    limit: int = Query(default=200, ge=1, le=500),
    session: Session = Depends(get_session),
) -> ServiceDependencyGraphResponse:
    """Return a bounded, credential-free service dependency projection."""
    total = session.scalar(select(func.count()).select_from(Service)) or 0
    services = list(
        session.scalars(select(Service).order_by(Service.name, Service.id).limit(limit))
    )
    ids = {service.id for service in services}
    persisted_graph = dependency_graph(session)
    graph = {service_id: persisted_graph.get(service_id, set()) & ids for service_id in ids}

    # Assign prerequisites to lower layers. If corrupted data contains a cycle,
    # keep the response bounded and mark the remaining nodes explicitly.
    layers: dict[str, int] = {}
    pending = set(ids)
    while pending:
        ready = sorted(service_id for service_id in pending if graph[service_id] <= layers.keys())
        if not ready:
            cycle_detected = True
            fallback_layer = max(layers.values(), default=-1) + 1
            layers.update({service_id: fallback_layer for service_id in pending})
            break
        cycle_detected = False
        for service_id in ready:
            layers[service_id] = 1 + max(
                (layers[dependency_id] for dependency_id in graph[service_id]), default=-1
            )
            pending.remove(service_id)

    nodes = []
    for service in services:
        latest = _latest(session, service.id)
        blockers = dependency_blockers(session, service.id)
        nodes.append(
            {
                "id": service.id,
                "name": service.name,
                "enabled": service.enabled,
                "health_state": _project_health(service, latest),
                "quality": latest.quality if latest else "UNOBSERVED",
                "layer": layers.get(service.id, 0),
                "dependencies_ready": not blockers,
                "blocker_count": len(blockers),
            }
        )
    edges = [
        {"prerequisite_id": dependency_id, "dependent_id": service_id}
        for service_id in sorted(graph)
        for dependency_id in sorted(graph[service_id])
    ]
    return ServiceDependencyGraphResponse(
        nodes=nodes,
        edges=edges,
        total=total,
        truncated=total > len(services),
        cycle_detected=cycle_detected if ids else False,
    )


@router.post("/services", response_model=ServiceResponse, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate, request: Request, session: Session = Depends(get_session)
) -> ServiceResponse:
    _require_same_origin(request)
    if session.get(Service, payload.id):
        raise HTTPException(status_code=409, detail="Service id already exists")
    if (
        session.scalar(select(func.count()).select_from(Service)) or 0
    ) >= request.app.state.settings.service_max_count:
        raise HTTPException(status_code=429, detail="Service registry capacity reached")
    _validate_adapter(payload, request.app.state.settings)
    now = utc_now()
    service = Service(**payload.model_dump(), registered_at=now, modified_at=now)
    session.add(service)
    session.add(
        ServiceEvent(
            service_id=service.id,
            event_type="SERVICE_DISCOVERED",
            occurred_at=now,
            source="REGISTRY",
        )
    )
    if service.enabled:
        session.add(
            AlertRule(
                name=f"{service.name} Health 상태",
                rule_type="SERVICE_HEALTH",
                target_type="SERVICE",
                target_id=service.id,
                enabled=True,
                consecutive_failures=service.failure_threshold,
                recovery_successes=service.recovery_threshold,
                cooldown_seconds=300,
                channel_ids=[],
            )
        )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Service id already exists") from exc
    return _serialize(service, None)


@router.get("/services/{service_id}", response_model=ServiceResponse)
def service_detail(service_id: str, session: Session = Depends(get_session)) -> ServiceResponse:
    service = session.get(Service, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    return _serialize(service, _latest(session, service.id))


@router.get("/services/{service_id}/dependencies", response_model=ServiceDependencyResponse)
def get_service_dependencies(
    service_id: str, session: Session = Depends(get_session)
) -> ServiceDependencyResponse:
    if session.get(Service, service_id) is None:
        raise HTTPException(status_code=404, detail="Service not found")
    required_ids = list(
        session.scalars(
            select(ServiceDependency.dependency_id)
            .where(ServiceDependency.service_id == service_id)
            .order_by(ServiceDependency.dependency_id)
        )
    )
    dependent_ids = list(
        session.scalars(
            select(ServiceDependency.service_id)
            .where(ServiceDependency.dependency_id == service_id)
            .order_by(ServiceDependency.service_id)
        )
    )
    requires = (
        [
            _serialize(row, _latest(session, row.id))
            for row in session.scalars(select(Service).where(Service.id.in_(required_ids)))
        ]
        if required_ids
        else []
    )
    blockers = dependency_blockers(session, service_id)
    return ServiceDependencyResponse(
        service_id=service_id,
        requires=[
            {
                "id": item.id,
                "name": item.name,
                "enabled": item.enabled,
                "health_state": item.health_state,
                "quality": item.quality,
            }
            for item in sorted(requires, key=lambda item: item.id)
        ],
        required_by=[
            {"id": row.id, "name": row.name}
            for row in session.scalars(select(Service).where(Service.id.in_(dependent_ids)))
        ]
        if dependent_ids
        else [],
        dependencies_ready=not blockers,
        blockers=blockers,
    )


@router.put("/services/{service_id}/dependencies", response_model=ServiceDependencyResponse)
def replace_service_dependencies(
    service_id: str,
    payload: ServiceDependencyInput,
    request: Request,
    session: Session = Depends(get_session),
) -> ServiceDependencyResponse:
    _require_same_origin(request)
    if session.get(Service, service_id) is None:
        raise HTTPException(status_code=404, detail="Service not found")
    if len(payload.requires) != len(set(payload.requires)):
        raise HTTPException(status_code=422, detail="Duplicate dependency ids are not allowed")
    if service_id in payload.requires:
        raise HTTPException(status_code=422, detail="A service cannot depend on itself")
    existing = set(session.scalars(select(Service.id).where(Service.id.in_(payload.requires))))
    if existing != set(payload.requires):
        raise HTTPException(status_code=422, detail="Unknown dependency service id")
    graph = dependency_graph(session)
    graph[service_id] = set(payload.requires)
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> bool:
        if node in visiting:
            return False
        if node in visited:
            return True
        visiting.add(node)
        if any(not visit(child) for child in graph.get(node, set())):
            return False
        visiting.remove(node)
        visited.add(node)
        return True

    if not all(visit(node) for node in graph):
        raise HTTPException(status_code=422, detail="Dependency graph cannot contain a cycle")
    session.query(ServiceDependency).filter(ServiceDependency.service_id == service_id).delete(
        synchronize_session=False
    )
    session.add_all(
        ServiceDependency(service_id=service_id, dependency_id=dependency_id)
        for dependency_id in sorted(payload.requires)
    )
    service = session.get(Service, service_id)
    service.modified_at = utc_now()
    session.commit()
    return get_service_dependencies(service_id, session)


@router.patch("/services/{service_id}", response_model=ServiceResponse)
def patch_service(
    service_id: str,
    payload: ServicePatch,
    request: Request,
    session: Session = Depends(get_session),
) -> ServiceResponse:
    _require_same_origin(request)
    service = session.get(Service, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    changes = payload.model_dump(exclude_unset=True)
    if "target_url" in changes:
        if service.adapter_type in {"HTTP", "BLOGPILOT", "PUBLICHUB", "IMMICH"}:
            try:
                validate_health_target(
                    changes["target_url"], request.app.state.settings.health_allowed_targets
                )
            except HealthTargetError as exc:
                raise HTTPException(
                    status_code=422, detail=f"Health target rejected: {exc}"
                ) from exc
    for key, value in changes.items():
        setattr(service, key, value)
    service.modified_at = utc_now()
    session.commit()
    return _serialize(service, _latest(session, service.id))


@router.get("/services/{service_id}/health")
def service_health(service_id: str, session: Session = Depends(get_session)) -> dict:
    service = session.get(Service, service_id)
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    latest = _latest(session, service.id)
    return _serialize(service, latest).model_dump(mode="json")


@router.get("/services/{service_id}/history", response_model=list[HealthHistoryItem])
def service_history(
    service_id: str,
    request: Request,
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[HealthHistoryItem]:
    if session.get(Service, service_id) is None:
        raise HTTPException(status_code=404, detail="Service not found")
    end_at = end or utc_now()
    start_at = start or end_at - timedelta(days=1)
    if start_at.tzinfo is None:
        start_at = start_at.replace(tzinfo=UTC)
    if end_at.tzinfo is None:
        end_at = end_at.replace(tzinfo=UTC)
    start_at, end_at = start_at.astimezone(UTC), end_at.astimezone(UTC)
    if start_at >= end_at or end_at - start_at > timedelta(
        days=request.app.state.settings.service_history_retention_days
    ):
        raise HTTPException(status_code=422, detail="Invalid history time range")
    rows = session.scalars(
        select(HealthCheckHistory)
        .where(
            HealthCheckHistory.service_id == service_id,
            HealthCheckHistory.checked_at >= start_at,
            HealthCheckHistory.checked_at <= end_at,
        )
        .order_by(HealthCheckHistory.checked_at.desc())
        .limit(limit)
    )
    return [
        HealthHistoryItem(
            checked_at=row.checked_at,
            result=row.result,
            http_status=row.http_status,
            response_ms=row.response_ms,
            error_type=row.error_type,
            consecutive_successes=row.consecutive_successes,
            consecutive_failures=row.consecutive_failures,
        )
        for row in rows
    ]


@router.get("/docker/containers")
def docker_containers(
    request: Request,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    candidates = list(
        session.scalars(
            select(Service)
            .where(Service.adapter_type == "DOCKER")
            .order_by(Service.name)
            .offset(offset)
            .limit(limit)
        )
    )
    collector_url = request.app.state.settings.docker_collector_url
    if collector_url:
        try:
            token = request.app.state.settings.docker_collector_token.get_secret_value()
            collector_request = URLRequest(
                f"{collector_url.rstrip('/')}/v1/containers",
                headers={"Authorization": f"Bearer {token}"},
            )
            with urlopen(collector_request, timeout=8) as response:
                payload = json.loads(response.read(2 * 1024 * 1024))
            if not isinstance(payload, dict):
                raise ValueError("invalid collector projection")
            if payload.get("source") not in {"DOCKER_COLLECTOR", "UNAVAILABLE"} or not isinstance(
                payload.get("items"), list
            ):
                raise ValueError("invalid collector projection")
            if any(not isinstance(item, dict) for item in payload["items"]):
                raise ValueError("invalid collector items")
            items = [_sanitize_docker_projection_item(item) for item in payload["items"]]
            quality = payload.get("quality", "UNKNOWN")
            if quality not in {"OBSERVED", "STALE", "UNKNOWN"}:
                raise ValueError("invalid collector quality")
            container_count = payload.get("container_count")
            refresh_duration_ms = payload.get("refresh_duration_ms")
            refresh_in_progress = payload.get("refresh_in_progress", False)
            refresh_attempt_duration_ms = payload.get("refresh_attempt_duration_ms")
            refresh_failures_total = payload.get("refresh_failures_total", 0)
            consecutive_refresh_failures = payload.get("consecutive_refresh_failures", 0)
            last_refresh_error = payload.get("last_refresh_error")
            error_categories = {"TIMEOUT", "TRANSPORT_ERROR", "PROJECTION_ERROR", "INTERNAL_ERROR"}
            if container_count is not None and (
                isinstance(container_count, bool)
                or not isinstance(container_count, int)
                or container_count < 0
            ):
                raise ValueError("invalid collector count")
            if refresh_duration_ms is not None:
                if isinstance(refresh_duration_ms, bool) or not isinstance(
                    refresh_duration_ms, (int, float)
                ):
                    raise ValueError("invalid collector duration")
                try:
                    finite_duration = math.isfinite(float(refresh_duration_ms))
                except OverflowError:
                    finite_duration = False
                if not finite_duration or refresh_duration_ms < 0:
                    raise ValueError("invalid collector duration")
            if not isinstance(refresh_in_progress, bool):
                raise ValueError("invalid collector refresh state")
            if refresh_attempt_duration_ms is not None:
                if isinstance(refresh_attempt_duration_ms, bool) or not isinstance(
                    refresh_attempt_duration_ms, (int, float)
                ):
                    raise ValueError("invalid collector attempt duration")
                try:
                    finite_attempt_duration = math.isfinite(float(refresh_attempt_duration_ms))
                except OverflowError:
                    finite_attempt_duration = False
                if not finite_attempt_duration or refresh_attempt_duration_ms < 0:
                    raise ValueError("invalid collector attempt duration")
            if container_count is not None and container_count != len(items):
                raise ValueError("collector count does not match projection")
            for counter in (refresh_failures_total, consecutive_refresh_failures):
                if (
                    isinstance(counter, bool)
                    or not isinstance(counter, int)
                    or not 0 <= counter <= 2**63 - 1
                ):
                    raise ValueError("invalid collector failure diagnostics")
            if last_refresh_error is not None and (
                not isinstance(last_refresh_error, str)
                or last_refresh_error not in error_categories
            ):
                raise ValueError("invalid collector failure category")
            request.app.state.docker_collector_status = (
                "STALE"
                if quality == "STALE"
                else "CONNECTED"
                if quality == "OBSERVED"
                else "UNAVAILABLE"
            )
            return {
                "source": payload["source"],
                "quality": quality,
                "observed_at": payload.get("observed_at"),
                "container_count": container_count,
                "refresh_duration_ms": refresh_duration_ms,
                "refresh_in_progress": refresh_in_progress,
                "refresh_attempt_duration_ms": refresh_attempt_duration_ms,
                "refresh_failures_total": refresh_failures_total,
                "consecutive_refresh_failures": consecutive_refresh_failures,
                "last_refresh_error": last_refresh_error,
                "items": items[offset : offset + limit],
                "registered_services": [
                    _serialize(item, _latest(session, item.id)) for item in candidates
                ],
                "total": len(items),
                "limit": limit,
                "offset": offset,
            }
        except (URLError, TimeoutError, ValueError, json.JSONDecodeError):
            request.app.state.docker_collector_status = "CONNECTION_FAILED"
            return {
                "source": "UNAVAILABLE",
                "quality": "NOT_CONFIGURED",
                "items": [],
                "registered_services": [
                    _serialize(item, _latest(session, item.id)) for item in candidates
                ],
                "total": 0,
                "limit": limit,
                "offset": offset,
            }
    # Discovery never registers a service without an administrator action.
    request.app.state.docker_collector_status = "NOT_CONFIGURED"
    return {
        "source": "UNAVAILABLE",
        "quality": "NOT_CONFIGURED",
        "items": [],
        "registered_services": [_serialize(item, _latest(session, item.id)) for item in candidates],
        "total": len(candidates),
        "limit": limit,
        "offset": offset,
    }


@router.get("/docker/containers/{container_id}")
def docker_container(container_id: str) -> dict:
    raise HTTPException(status_code=503, detail="Docker collector is not configured")


@router.get("/retention/preview")
def retention_preview(request: Request, session: Session = Depends(get_session)) -> dict:
    """Estimate current raw/service/event rows eligible for the next cleanup run."""
    now = utc_now()
    settings = request.app.state.settings
    cutoffs = {
        "raw_metrics": now - timedelta(days=settings.history_retention_days),
        "health_history": now - timedelta(days=settings.service_history_retention_days),
        "events": now - timedelta(days=settings.event_retention_days),
    }
    eligible = {
        "raw_metrics": session.scalar(
            select(func.count())
            .select_from(HostMetric)
            .where(HostMetric.measured_at < cutoffs["raw_metrics"])
        )
        or 0,
        "health_history": session.scalar(
            select(func.count())
            .select_from(HealthCheckHistory)
            .where(HealthCheckHistory.checked_at < cutoffs["health_history"])
        )
        or 0,
        "events": session.scalar(
            select(func.count())
            .select_from(ServiceEvent)
            .where(ServiceEvent.occurred_at < cutoffs["events"])
        )
        or 0,
    }
    for resolution, retention_days in (
        ("5m", settings.aggregate_5m_retention_days),
        ("1h", settings.aggregate_1h_retention_days),
        ("1d", settings.aggregate_1d_retention_days),
    ):
        eligible[f"aggregate_{resolution}"] = (
            session.scalar(
                select(func.count())
                .select_from(HostMetricAggregate)
                .where(
                    HostMetricAggregate.resolution == resolution,
                    HostMetricAggregate.bucket_start < now - timedelta(days=retention_days),
                )
            )
            or 0
        )
    return {
        "as_of": now,
        "eligible_row_counts": eligible,
        "total_eligible_rows": sum(eligible.values()),
        "policies_days": {
            "raw_metrics": settings.history_retention_days,
            "health_history": settings.service_history_retention_days,
            "events": settings.event_retention_days,
            "aggregate_5m": settings.aggregate_5m_retention_days,
            "aggregate_1h": settings.aggregate_1h_retention_days,
            "aggregate_1d": settings.aggregate_1d_retention_days,
        },
        "deletes_data": False,
    }


@router.get("/events")
def list_events(
    request: Request,
    start: datetime | None = None,
    end: datetime | None = None,
    service_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
) -> dict:
    if start and end:
        start_at = start.replace(tzinfo=UTC) if start.tzinfo is None else start.astimezone(UTC)
        end_at = end.replace(tzinfo=UTC) if end.tzinfo is None else end.astimezone(UTC)
        if start_at >= end_at or end_at - start_at > timedelta(
            days=request.app.state.settings.event_retention_days
        ):
            raise HTTPException(status_code=422, detail="Invalid event time range")
        start, end = start_at, end_at
    query = select(ServiceEvent)
    if start:
        query = query.where(ServiceEvent.occurred_at >= start)
    if end:
        query = query.where(ServiceEvent.occurred_at <= end)
    if service_id:
        query = query.where(ServiceEvent.service_id == service_id)
    count = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(ServiceEvent.occurred_at.desc()).offset(offset).limit(limit)
    )
    return {
        "items": [
            EventResponse(
                id=row.id,
                service_id=row.service_id,
                event_type=row.event_type,
                previous_state=row.previous_state,
                new_state=row.new_state,
                occurred_at=row.occurred_at,
                source=row.source,
                error_type=row.error_type,
            ).model_dump(mode="json")
            for row in rows
        ],
        "total": count,
        "limit": limit,
        "offset": offset,
    }


@router.get("/events/summary")
def event_summary(session: Session = Depends(get_session)) -> dict:
    cutoff = utc_now() - timedelta(days=1)
    rows = session.execute(
        select(ServiceEvent.event_type, func.count())
        .where(ServiceEvent.occurred_at >= cutoff)
        .group_by(ServiceEvent.event_type)
    ).all()
    return {"window_start_utc": cutoff.isoformat(), "counts": {key: count for key, count in rows}}


@router.get("/characters/states", response_model=list[CharacterState])
def character_states(session: Session = Depends(get_session)) -> list[CharacterState]:
    result = []
    services = session.scalars(select(Service).order_by(Service.name))
    for service in services:
        obs = _latest(session, service.id)
        health = obs.health_state if obs else "UNKNOWN"
        if obs and (utc_now() - obs.observed_at).total_seconds() > max(
            60, service.check_interval_seconds * 3
        ):
            health = "STALE"
        task_state = obs.task_state if obs else "UNKNOWN"
        recovery = session.scalar(
            select(ActionRequest)
            .where(
                ActionRequest.service_id == service.id,
                or_(
                    ActionRequest.status.in_(
                        (
                            "AWAITING_APPROVAL",
                            "APPROVED",
                            "QUEUED",
                            "RUNNING",
                            "VERIFYING",
                            "UNKNOWN_OUTCOME",
                        )
                    ),
                    and_(
                        ActionRequest.verification_completed_at.is_not(None),
                        ActionRequest.verification_completed_at
                        >= utc_now() - timedelta(minutes=15),
                    ),
                ),
            )
            .order_by(
                func.coalesce(
                    ActionRequest.verification_completed_at,
                    ActionRequest.started_at,
                    ActionRequest.requested_at,
                ).desc()
            )
            .limit(1)
        )
        policy = session.scalar(
            select(RecoveryPolicy).where(RecoveryPolicy.service_id == service.id)
        )
        policy_evaluation = (
            session.scalar(
                select(RecoveryPolicyEvaluation).where(
                    RecoveryPolicyEvaluation.policy_id == policy.id
                )
            )
            if policy
            else None
        )
        recovery_status = (
            "CIRCUIT_OPEN"
            if policy and policy.circuit_open
            else recovery.status
            if recovery
            else policy_evaluation.last_result
            if policy_evaluation
            else None
        )
        if not service.enabled or health == "OFFLINE":
            state, reason = (
                "OFFLINE",
                "service disabled" if not service.enabled else "service offline",
            )
        elif health == "UNHEALTHY":
            state, reason = "ERROR", "health check unhealthy"
        elif health == "DEGRADED":
            state, reason = "WARNING", "health degraded"
        elif health in {"UNKNOWN", "STALE"}:
            state, reason = "UNKNOWN", "no recent confirmed observation"
        elif task_state == "RUNNING":
            state, reason = "WORKING", "confirmed task running"
        elif (
            task_state in {"SUCCESS", "FAILED"}
            and obs
            and obs.task_completed_at
            and utc_now() - obs.task_completed_at <= timedelta(minutes=5)
        ):
            state, reason = (
                ("SUCCESS", "recent task success")
                if task_state == "SUCCESS"
                else ("ERROR", "recent task failure")
            )
        elif task_state == "IDLE":
            state, reason = "IDLE", "confirmed idle task state"
        else:
            state, reason = "UNKNOWN", "task state unavailable"
        result.append(
            CharacterState(
                service_id=service.id,
                state=state,
                reason=reason,
                observed_at=obs.observed_at if obs else None,
                task_completed_at=obs.task_completed_at if obs else None,
                recovery_action=recovery.action_type if recovery else None,
                recovery_status=recovery_status,
                recovery_reason=(
                    policy.circuit_open_reason
                    if policy and policy.circuit_open
                    else policy_evaluation.last_reason
                    if policy_evaluation
                    else recovery.result_code
                    if recovery
                    else None
                ),
                recovery_cooldown_until=(
                    policy_evaluation.cooldown_until if policy_evaluation else None
                ),
                recovery_consecutive_failures=(
                    policy_evaluation.consecutive_failures if policy_evaluation else 0
                ),
                recovery_incident_attempts=(
                    policy_evaluation.incident_attempt_count if policy_evaluation else 0
                ),
                recovery_hourly_attempts=(
                    policy_evaluation.hourly_attempt_count if policy_evaluation else 0
                ),
                recovery_daily_attempts=(
                    policy_evaluation.daily_attempt_count if policy_evaluation else 0
                ),
                recovery_admin_required=bool(policy and policy.circuit_open),
            )
        )
    return result


@router.get("/dashboard/summary")
def dashboard_summary(session: Session = Depends(get_session)) -> dict:
    return {
        "services": services_summary(session),
        "events_last_24h": event_summary(session)["counts"],
        "docker": {"source": "UNAVAILABLE", "quality": "NOT_CONFIGURED"},
    }
