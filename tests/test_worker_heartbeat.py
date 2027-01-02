import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from homepilot.core.config import Settings
from homepilot.services.worker_heartbeat import (
    sleep_with_worker_heartbeat,
    worker_state,
    worker_status_projection,
)


class FakeTask:
    def __init__(self, *, done: bool = False, cancelled: bool = False) -> None:
        self._done = done
        self._cancelled = cancelled

    def done(self) -> bool:
        return self._done

    def cancelled(self) -> bool:
        return self._cancelled


def test_worker_state_requires_a_recent_iteration_heartbeat() -> None:
    now = datetime.now(UTC)
    task = FakeTask()

    assert worker_state(task, now, now=now) == "RUNNING"
    assert worker_state(task, None, now=now) == "STARTING"
    assert worker_state(task, now - timedelta(seconds=91), now=now) == "STALE"
    assert worker_state(task, now, now=now, configured=False) == "NOT_CONFIGURED"
    assert worker_state(None, None, now=now) == "NOT_STARTED"
    assert worker_state(FakeTask(done=True), now, now=now) == "FAILED"
    assert worker_state(FakeTask(done=True, cancelled=True), now, now=now) == "STOPPED"


def test_worker_monitor_reports_its_own_liveness() -> None:
    now = datetime.now(UTC)
    task = FakeTask()
    app = SimpleNamespace(
        state=SimpleNamespace(
            settings=Settings(_env_file=None),
            worker_heartbeats={"worker_health_monitor": now},
            worker_health_monitor_task=task,
        )
    )

    projection = worker_status_projection(app, now=now)

    assert projection["worker_health_monitor"] == ("RUNNING", now)
    task._done = True
    assert worker_status_projection(app, now=now)["worker_health_monitor"][0] == "FAILED"


def test_configured_idle_wait_refreshes_heartbeat_without_weakening_stale_limit(
    monkeypatch,
) -> None:
    import homepilot.services.worker_heartbeat as heartbeat_module

    app = SimpleNamespace(state=SimpleNamespace(worker_heartbeats={}))
    touches: list[str] = []

    def record_touch(target, name):
        target.state.worker_heartbeats[name] = datetime.now(UTC)
        touches.append(name)

    monkeypatch.setattr(heartbeat_module, "touch_worker_heartbeat", record_touch)

    asyncio.run(
        sleep_with_worker_heartbeat(
            app,
            "statistical_analysis",
            0.12,
            heartbeat_interval_seconds=0.01,
        )
    )

    assert len(touches) >= 4
    assert set(touches) == {"statistical_analysis"}
    assert worker_state(FakeTask(), datetime.now(UTC) - timedelta(seconds=91)) == "STALE"
