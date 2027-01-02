from scripts.soak_test import wait_for_container_state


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
