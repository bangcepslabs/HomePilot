"""In-process progress markers for long-running background loops."""

from datetime import UTC, datetime
from typing import Any

WORKER_STALE_AFTER_SECONDS = 90


def touch_worker_heartbeat(app: Any, worker_name: str) -> None:
    """Record that a worker began another loop iteration."""
    app.state.worker_heartbeats[worker_name] = datetime.now(UTC)


def worker_state(
    task: Any,
    heartbeat_at: datetime | None,
    *,
    configured: bool = True,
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
    if age > WORKER_STALE_AFTER_SECONDS:
        return "STALE"
    return "RUNNING"
