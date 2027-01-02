from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from homepilot.core.config import Settings
from homepilot.services.worker_heartbeat import worker_state, worker_status_projection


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


def test_slow_configured_loops_are_not_marked_stale_before_their_cadence() -> None:
    now = datetime.now(UTC)
    settings = Settings(
        _env_file=None,
        collection_interval_seconds=300,
        analysis_interval_seconds=3600,
        worker_health_sample_interval_seconds=600,
    )
    app = SimpleNamespace(
        state=SimpleNamespace(
            settings=settings,
            worker_heartbeats={
                "host_metrics_collector": now - timedelta(seconds=500),
                "statistical_analysis": now - timedelta(seconds=7_200),
                "worker_health_monitor": now - timedelta(seconds=1_200),
            },
            collector_task=FakeTask(),
            analysis_task=FakeTask(),
            worker_health_monitor_task=FakeTask(),
        )
    )

    projection = worker_status_projection(app, now=now)

    assert projection["host_metrics_collector"][0] == "RUNNING"
    assert projection["statistical_analysis"][0] == "RUNNING"
    assert projection["worker_health_monitor"][0] == "RUNNING"
    app.state.worker_heartbeats["statistical_analysis"] = now - timedelta(seconds=7_231)
    assert worker_status_projection(app, now=now)["statistical_analysis"][0] == "STALE"
