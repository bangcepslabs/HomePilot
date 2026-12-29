from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class AdapterObservation:
    source: str
    adapter_version: str = "1"
    connection_state: str = "UNKNOWN"
    execution_state: str = "UNKNOWN"
    health_state: str = "UNKNOWN"
    database_state: str = "UNKNOWN"
    service_version: str | None = None
    uptime_seconds: float | None = None
    task_state: str = "UNKNOWN"
    task_name: str | None = None
    task_started_at: datetime | None = None
    task_completed_at: datetime | None = None
    error_type: str | None = None
    quality: str = "OBSERVED"
    capabilities: tuple[str, ...] = ()
    unresolved_event_count: int | None = None
    last_job_success_at: datetime | None = None
    last_job_failure_at: datetime | None = None
    http_status: int | None = None
    response_ms: float | None = None
    success: bool | None = None


class ServiceAdapter(Protocol):
    async def observe(self, service) -> AdapterObservation: ...


class MockAdapter:
    async def observe(self, service) -> AdapterObservation:
        return AdapterObservation(source="MOCK", quality="MOCK", health_state="UNKNOWN")


def parse_docker_container(summary: dict[str, Any]) -> dict[str, Any]:
    """Return a strict public projection; never retain raw inspect fields."""
    state = summary.get("State") or {}
    config = summary.get("Config") or {}
    host_config = summary.get("HostConfig") or {}
    health = (state.get("Health") or {}).get("Status")
    state_name = state.get("Status")
    execution = {
        "running": "RUNNING",
        "exited": "STOPPED",
        "paused": "PAUSED",
        "restarting": "RESTARTING",
        "created": "STOPPED",
    }.get(state_name, "UNKNOWN")
    health_state = {
        "healthy": "HEALTHY",
        "unhealthy": "UNHEALTHY",
        "starting": "DEGRADED",
    }.get(health, "UNKNOWN")
    created = _parse_time(summary.get("Created"))
    started = _parse_time(state.get("StartedAt"))
    finished = _parse_time(state.get("FinishedAt"))
    names = summary.get("Names") or []
    return {
        "container_id": str(summary["Id"])[:64] if summary.get("Id") else None,
        "container_name": str(names[0]).lstrip("/")[:255] if names else None,
        "image": str(config["Image"])[:512] if config.get("Image") else None,
        "execution_state": execution,
        "health_state": health_state,
        "health_check_defined": health is not None,
        "created_at": created,
        "started_at": started,
        "finished_at": finished,
        "restart_count": _optional_nonnegative(summary.get("RestartCount")),
        "memory_limit_bytes": _optional_nonnegative(host_config.get("Memory")),
        "source": "MOCK",
        "quality": "MOCK",
    }


def parse_docker_stats(stats: dict[str, Any]) -> dict[str, int | float | None]:
    cpu = stats.get("cpu_stats") or {}
    previous = stats.get("precpu_stats") or {}
    cpu_now = _optional_nonnegative((cpu.get("cpu_usage") or {}).get("total_usage"))
    cpu_before = _optional_nonnegative((previous.get("cpu_usage") or {}).get("total_usage"))
    system_now = _optional_nonnegative(cpu.get("system_cpu_usage"))
    system_before = _optional_nonnegative(previous.get("system_cpu_usage"))
    cores = len((cpu.get("cpu_usage") or {}).get("percpu_usage") or [])
    memory = stats.get("memory_stats") or {}
    memory_usage = _optional_nonnegative(memory.get("usage"))
    network = stats.get("networks") or {}
    rx = [_optional_nonnegative(v.get("rx_bytes")) for v in network.values()]
    tx = [_optional_nonnegative(v.get("tx_bytes")) for v in network.values()]
    block = (stats.get("blkio_stats") or {}).get("io_service_bytes_recursive") or []
    read_bytes = [
        _optional_nonnegative(item.get("value"))
        for item in block
        if str(item.get("op", "")).casefold() == "read"
    ]
    write_bytes = [
        _optional_nonnegative(item.get("value"))
        for item in block
        if str(item.get("op", "")).casefold() == "write"
    ]
    cpu_delta = cpu_now - cpu_before if cpu_now is not None and cpu_before is not None else None
    system_delta = (
        system_now - system_before if system_now is not None and system_before is not None else None
    )
    cpu_percent = (
        cpu_delta / system_delta * cores * 100.0
        if cpu_delta is not None and system_delta and system_delta > 0 and cores
        else None
    )

    def total(values):
        return sum(values) if values and all(value is not None for value in values) else None

    return {
        "cpu_percent": cpu_percent,
        "memory_usage_bytes": memory_usage,
        "memory_limit_bytes": _optional_nonnegative(memory.get("limit")),
        "network_rx_bytes": total(rx),
        "network_tx_bytes": total(tx),
        "block_read_bytes": total(read_bytes),
        "block_write_bytes": total(write_bytes),
    }


def _optional_nonnegative(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return None


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or value.startswith("0001-"):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None
