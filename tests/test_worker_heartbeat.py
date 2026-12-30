from datetime import UTC, datetime, timedelta

from homepilot.services.worker_heartbeat import worker_state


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
