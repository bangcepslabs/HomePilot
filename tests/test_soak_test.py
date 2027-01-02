from scripts.soak_test import record_collector_state, wait_for_container_state


class Response:
    status_code = 200

    def __init__(self, state: str) -> None:
        self._state = state

    def json(self) -> dict:
        return {
            "items": [
                {
                    "container_name": "hp-soak-test-0",
                    "execution_state": self._state,
                    "metrics_state": "NOT_RUNNING" if self._state == "STOPPED" else "RUNNING",
                }
            ]
        }


class Client:
    def __init__(self, *states: str) -> None:
        self._responses = iter(states)

    def get(self, _path: str) -> Response:
        return Response(next(self._responses))


def test_wait_for_container_state_accepts_stopped_projection_after_cache_refresh(monkeypatch):
    monkeypatch.setattr("scripts.soak_test.time.sleep", lambda _seconds: None)

    result = wait_for_container_state(
        Client("RUNNING", "STOPPED"), "hp-soak-test-0", "STOPPED"
    )

    assert result["execution_state"] == "STOPPED"
    assert result["metrics_state"] == "NOT_RUNNING"


def test_collector_state_evidence_counts_failures_and_bounds_redacted_samples():
    evidence = {"collector_errors": 0, "collector_error_samples": []}
    phase = {"services": 30, "collector_state_counts": {}}

    record_collector_state(
        evidence,
        phase,
        {
            "source": "DOCKER_COLLECTOR",
            "quality": "STALE",
            "observed_at": "2027-01-02T00:00:00+00:00",
            "age_seconds": 16.0,
        },
        "2027-01-02T00:00:16+00:00",
    )
    record_collector_state(
        evidence,
        phase,
        {"source": "DOCKER_COLLECTOR", "quality": "OBSERVED"},
        "2027-01-02T00:00:17+00:00",
    )

    assert evidence["collector_errors"] == 1
    assert evidence["collector_error_samples"][0]["age_seconds"] == 16.0
    assert phase["collector_state_counts"] == {
        "DOCKER_COLLECTOR:STALE": 1,
        "DOCKER_COLLECTOR:OBSERVED": 1,
    }
