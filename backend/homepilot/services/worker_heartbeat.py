"""In-process progress markers for long-running background loops."""

from datetime import UTC, datetime
from typing import Any

from homepilot.core.config import RecoveryExecutorMode, RuntimeEnvironment

WORKER_STALE_AFTER_SECONDS = 90


def touch_worker_heartbeat(app: Any, worker_name: str) -> None:
    """Record that a worker began another loop iteration."""
    app.state.worker_heartbeats[worker_name] = datetime.now(UTC)


def worker_state(
    task: Any,
    heartbeat_at: datetime | None,
    *,
    configured: bool = True,
    stale_after_seconds: float = WORKER_STALE_AFTER_SECONDS,
    now: datetime | None = None,
) -> str:
    if not configured:
        return "NOT_CONFIGURED"
    if task is None:
        return "NOT_STARTED"
    if task.cancelled():
        return "STOPPED"
    if task.done():
        return "FAILED"
    if heartbeat_at is None:
        return "STARTING"
    current = now or datetime.now(UTC)
    age = max(0.0, (current - heartbeat_at).total_seconds())
    if age > stale_after_seconds:
        return "STALE"
    return "RUNNING"


def worker_status_projection(
    app: Any, *, now: datetime | None = None
) -> dict[str, tuple[str, datetime | None]]:
    """Return a bounded, non-sensitive snapshot of configured background loops."""
    state = app.state
    settings = state.settings
    heartbeats = getattr(state, "worker_heartbeats", {})
    tasks = {
        "host_metrics_collector": getattr(state, "collector_task", None),
        "service_monitor": getattr(state, "service_monitor_task", None),
        "alert_engine": getattr(state, "alert_task", None),
        "recovery_worker": getattr(state, "recovery_worker_task", None),
        "statistical_analysis": getattr(state, "analysis_task", None),
        "ai_analysis": getattr(state, "ai_task", None),
        "worker_health_monitor": getattr(state, "worker_health_monitor_task", None),
    }
    configured = {
        "recovery_worker": settings.environment is RuntimeEnvironment.TEST
        and settings.recovery_executor_mode
        in {
            RecoveryExecutorMode.MOCK,
            RecoveryExecutorMode.LOOPBACK_FIXTURE,
        }
    }
    # Some loops intentionally sleep for configurable intervals. Their
    # heartbeat age must be compared with that cadence, not a global 90s
    # threshold, or healthy low-frequency workers appear stale.
    stale_after = {
        "host_metrics_collector": max(
            WORKER_STALE_AFTER_SECONDS,
            (settings.collection_interval_seconds * 2) + 30,
        ),
        "statistical_analysis": max(
            WORKER_STALE_AFTER_SECONDS,
            (settings.analysis_interval_seconds * 2) + 30,
        ),
        "worker_health_monitor": max(
            WORKER_STALE_AFTER_SECONDS,
            (settings.worker_health_sample_interval_seconds * 2) + 30,
        ),
    }
    return {
        name: (
            worker_state(
                task,
                heartbeats.get(name),
                configured=configured.get(name, True),
                stale_after_seconds=stale_after.get(name, WORKER_STALE_AFTER_SECONDS),
                now=now,
            ),
            heartbeats.get(name),
        )
        for name, task in tasks.items()
    }
