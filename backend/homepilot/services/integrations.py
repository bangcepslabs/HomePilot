"""Read-only, bounded adapters for explicitly allowlisted service endpoints."""

from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from homepilot.services.adapters import AdapterObservation, ServiceAdapter
from homepilot.services.healthcheck import SafeJSONRequestError, get_json

ADAPTER_CONTRACT_VERSION = "1.0"


@dataclass(frozen=True)
class AdapterContext:
    allowed_targets: list[str]


def _endpoint(base_url: str | None, route: str, *, immich: bool = False) -> str:
    if not base_url:
        raise ValueError("target_required")
    parsed = urlsplit(base_url)
    path = parsed.path.rstrip("/")
    if path.endswith("/api"):
        path = path[:-4]
    return urlunsplit((parsed.scheme, parsed.netloc, f"{path}/api{route}", "", ""))


def _immich_endpoint(base_url: str | None, route: str) -> str:
    if not base_url:
        raise ValueError("target_required")
    parsed = urlsplit(base_url)
    prefix = parsed.path.rstrip("/")
    if prefix.endswith("/api"):
        prefix = prefix[:-4]
    path = f"{prefix}/api{route}"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


class _JSONAdapter:
    source = "HTTP"
    adapter_type = "HTTP"

    def __init__(self, context: AdapterContext):
        self.context = context

    async def _get(self, service, route: str, *, immich: bool = False):
        endpoint = (
            _immich_endpoint(service.target_url, route)
            if immich
            else _endpoint(service.target_url, route)
        )
        return await get_json(
            endpoint,
            allowed_targets=self.context.allowed_targets,
            timeout=service.timeout_seconds,
            max_bytes=16_384,
        )

    def _failed(self, error: SafeJSONRequestError) -> AdapterObservation:
        connection = "AUTH_REQUIRED" if error.code == "authentication_required" else "DISCONNECTED"
        return AdapterObservation(
            source=self.source,
            adapter_version=ADAPTER_CONTRACT_VERSION,
            connection_state=connection,
            health_state="UNHEALTHY" if error.code == "http_error" else "UNKNOWN",
            error_type=error.code,
            quality="UNAVAILABLE",
            http_status=error.status,
            response_ms=error.response_ms,
            success=False,
            capabilities=("service_health",),
        )


class BlogPilotAdapter(_JSONAdapter):
    source = "BLOGPILOT"
    adapter_type = "BLOGPILOT"

    async def observe(self, service) -> AdapterObservation:
        try:
            response = await self._get(service, "/v1/monitoring/status")
        except SafeJSONRequestError as exc:
            return self._failed(exc)
        body = response.value
        operations = body.get("operations")
        events = body.get("events")
        if (
            body.get("service") not in {"ok", "degraded", "down"}
            or body.get("database") not in {"ok", "down", "unknown"}
            or not isinstance(operations, dict)
            or not isinstance(events, list)
        ):
            return AdapterObservation(
                source=self.source,
                adapter_version=ADAPTER_CONTRACT_VERSION,
                connection_state="CONNECTED",
                error_type="invalid_schema",
                quality="INVALID",
                http_status=response.status,
                response_ms=response.response_ms,
                success=False,
                capabilities=("service_health", "database_health", "operations_summary"),
            )
        uptime = body.get("uptime_seconds")
        version = body.get("version")
        if not isinstance(uptime, int) or uptime < 0:
            uptime = None
        if not isinstance(version, str) or len(version) > 128:
            version = None
        service_health = {"ok": "HEALTHY", "degraded": "DEGRADED", "down": "UNHEALTHY"}[
            body["service"]
        ]
        return AdapterObservation(
            source=self.source,
            adapter_version=ADAPTER_CONTRACT_VERSION,
            connection_state="CONNECTED",
            health_state=service_health,
            database_state={
                "ok": "HEALTHY",
                "down": "UNHEALTHY",
                "unknown": "UNKNOWN",
            }[body["database"]],
            service_version=version,
            uptime_seconds=uptime,
            # Worker online/offline is not an actual generation or publishing job state.
            task_state="UNKNOWN",
            error_type=None if service_health == "HEALTHY" else "service_unhealthy",
            quality="OBSERVED",
            capabilities=(
                "service_health",
                "database_health",
                "version",
                "uptime",
                "operations_summary",
                "unresolved_event_count",
            ),
            unresolved_event_count=min(len(events), 50),
            http_status=response.status,
            response_ms=response.response_ms,
            success=service_health == "HEALTHY",
        )


class PublicHubAdapter(_JSONAdapter):
    source = "PUBLICHUB"
    adapter_type = "PUBLICHUB"

    async def observe(self, service) -> AdapterObservation:
        try:
            response = await self._get(service, "/v1/health")
        except SafeJSONRequestError as exc:
            return self._failed(exc)
        state = response.value.get("status")
        if state not in {"UP", "DOWN"}:
            return AdapterObservation(
                source=self.source,
                adapter_version=ADAPTER_CONTRACT_VERSION,
                connection_state="CONNECTED",
                error_type="invalid_schema",
                quality="INVALID",
                http_status=response.status,
                response_ms=response.response_ms,
                success=False,
                capabilities=("service_health", "database_health"),
            )
        healthy = state == "UP" and response.status == 200
        return AdapterObservation(
            source=self.source,
            adapter_version=ADAPTER_CONTRACT_VERSION,
            connection_state="CONNECTED",
            health_state="HEALTHY" if healthy else "UNHEALTHY",
            database_state="HEALTHY" if healthy else "UNHEALTHY",
            task_state="UNKNOWN",
            error_type=None if healthy else "service_unhealthy",
            quality="OBSERVED",
            capabilities=("service_health", "database_health"),
            http_status=response.status,
            response_ms=response.response_ms,
            success=healthy,
        )


class ImmichAdapter(_JSONAdapter):
    source = "IMMICH"
    adapter_type = "IMMICH"

    async def observe(self, service) -> AdapterObservation:
        try:
            ping = await self._get(service, "/server/ping", immich=True)
        except SafeJSONRequestError as exc:
            return self._failed(exc)
        if ping.value.get("res") != "pong":
            return AdapterObservation(
                source=self.source,
                adapter_version=ADAPTER_CONTRACT_VERSION,
                connection_state="CONNECTED",
                health_state="UNKNOWN",
                error_type="invalid_schema",
                quality="INVALID",
                http_status=ping.status,
                response_ms=ping.response_ms,
                success=False,
                capabilities=("service_health",),
            )
        try:
            version_response = await self._get(service, "/server/version", immich=True)
        except SafeJSONRequestError:
            version = None
        else:
            version_value = version_response.value
            components = (
                version_value.get("major"),
                version_value.get("minor"),
                version_value.get("patch"),
            )
            version = ".".join(str(part) for part in components) if all(
                isinstance(part, int) and 0 <= part <= 999 for part in components
            ) else None
            prerelease = version_value.get("prerelease")
            if version and isinstance(prerelease, str) and prerelease:
                version = f"{version}-{prerelease[:64]}"
        return AdapterObservation(
            source=self.source,
            adapter_version=ADAPTER_CONTRACT_VERSION,
            connection_state="CONNECTED",
            health_state="HEALTHY",
            service_version=version,
            task_state="UNKNOWN",
            quality="OBSERVED" if version else "PARTIAL",
            capabilities=("service_health", "version"),
            http_status=ping.status,
            response_ms=ping.response_ms,
            success=True,
        )


def build_adapter(adapter_type: str, settings) -> ServiceAdapter | None:
    context = AdapterContext(allowed_targets=settings.health_allowed_targets)
    return {
        "BLOGPILOT": BlogPilotAdapter(context),
        "PUBLICHUB": PublicHubAdapter(context),
        "IMMICH": ImmichAdapter(context),
    }.get(adapter_type)
