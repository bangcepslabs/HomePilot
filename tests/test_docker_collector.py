import json
from datetime import UTC, datetime, timedelta

from homepilot.services import docker_collector


def test_projection_drops_environment_mounts_and_unapproved_labels(monkeypatch):
    calls = []

    def fake_get(path):
        calls.append(path)
        if path == "/containers/json?all=1&limit=200":
            return [{"Id": "a" * 64}]
        if path.endswith("/json"):
            return {
                "Id": "a" * 64,
                "Name": "/demo",
                "Config": {
                    "Image": "demo:1",
                    "Env": ["PASSWORD=secret-value"],
                    "Labels": {
                        "com.docker.compose.project": "pilot",
                        "com.docker.compose.service": "web",
                        "private.token": "do-not-forward",
                    },
                },
                "HostConfig": {"Memory": 1234, "Binds": ["/private:/data"]},
                "State": {"Status": "running", "StartedAt": "2026-01-01T00:00:00Z"},
                "RestartCount": 2,
            }
        return {
            "cpu_stats": {},
            "precpu_stats": {},
            "memory_stats": {"usage": 99, "limit": 1000},
            "networks": {},
            "blkio_stats": {},
        }

    monkeypatch.setattr(docker_collector, "docker_get", fake_get)
    item = docker_collector.get_projection()[0]
    serialized = str(item)
    assert item["container_name"] == "demo"
    assert item["compose_project"] == "pilot"
    assert item["compose_service"] == "web"
    assert item["source"] == "DOCKER_COLLECTOR"
    assert "secret-value" not in serialized
    assert "private.token" not in serialized
    assert "/private" not in serialized
    assert "Binds" not in serialized
    assert calls[0] == "/containers/json?all=1&limit=200"
    assert all(call.startswith("/containers/") for call in calls)


def test_compose_label_with_path_or_secret_like_value_is_dropped(monkeypatch):
    monkeypatch.setattr(
        docker_collector,
        "docker_get",
        lambda path: (
            [{"Id": "b" * 64}]
            if path.startswith("/containers/json")
            else (
                {
                    "Id": "b" * 64,
                    "Name": "/safe",
                    "Config": {
                        "Image": "safe:latest",
                        "Labels": {
                            "com.docker.compose.project": "../../private",
                        },
                    },
                    "State": {"Status": "running"},
                }
                if path.endswith("/json")
                else {
                    "cpu_stats": {},
                    "precpu_stats": {},
                    "memory_stats": {},
                    "networks": {},
                    "blkio_stats": {},
                }
            )
        ),
    )
    assert docker_collector.get_projection()[0]["compose_project"] is None


def test_collector_http_surface_rejects_control_methods():
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    server = docker_collector.BoundedHTTPServer(("127.0.0.1", 0), docker_collector.Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        upgrade = Request(
            f"http://127.0.0.1:{server.server_port}/v1/containers",
            headers={"Connection": "Upgrade", "Upgrade": "websocket"},
        )
        try:
            urlopen(upgrade)
        except HTTPError as error:
            assert error.code == 400
        else:
            raise AssertionError("collector accepted a protocol upgrade")
        request = Request(
            f"http://127.0.0.1:{server.server_port}/containers/demo/start", method="POST"
        )
        try:
            urlopen(request)
        except HTTPError as error:
            assert error.code == 405
        else:
            raise AssertionError("collector accepted a control request")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_collector_rejects_path_normalization_and_query_bypass():
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import urlopen

    server = docker_collector.BoundedHTTPServer(("127.0.0.1", 0), docker_collector.Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        for path in ("/v1/containers?all=1", "/v1/%63ontainers", "/v1/containers/../containers"):
            try:
                urlopen(f"http://127.0.0.1:{server.server_port}{path}")
            except HTTPError as error:
                assert error.code == 404
            else:
                raise AssertionError(f"collector accepted noncanonical path: {path}")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_collector_projection_requires_internal_bearer_token(monkeypatch):
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen

    monkeypatch.setattr(docker_collector, "COLLECTOR_TOKEN", "x" * 40)
    monkeypatch.setattr(
        docker_collector,
        "get_projection",
        lambda: [{"created_at": datetime(2026, 1, 1, tzinfo=UTC)}],
    )
    server = docker_collector.BoundedHTTPServer(("127.0.0.1", 0), docker_collector.Handler)
    server.projection_cache.update(docker_collector.get_projection())
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_port}/v1/containers"
        try:
            urlopen(url)
        except HTTPError as error:
            assert error.code == 401
        else:
            raise AssertionError("collector accepted an unauthenticated request")
        request = Request(url, headers={"Authorization": f"Bearer {'x' * 40}"})
        with urlopen(request) as response:
            assert response.status == 200
            payload = json.load(response)
            assert payload["items"][0]["created_at"] == "2026-01-01T00:00:00+00:00"
            assert payload["quality"] == "OBSERVED"
            assert payload["observed_at"] is not None
        with urlopen(f"http://127.0.0.1:{server.server_port}/ready") as response:
            assert response.status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_projection_cache_reports_unknown_then_stale_without_fabricating_health():
    cache = docker_collector.ProjectionCache()
    assert cache.snapshot()["source"] == "UNAVAILABLE"
    assert cache.snapshot()["quality"] == "UNKNOWN"
    assert cache.snapshot()["items"] == []

    observed_at = datetime(2026, 12, 21, tzinfo=UTC)
    cache.update([{"execution_state": "RUNNING", "health_state": "HEALTHY"}], observed_at)
    fresh = cache.snapshot(now=observed_at + timedelta(seconds=5))
    stale = cache.snapshot(now=observed_at + timedelta(seconds=16))

    assert fresh["quality"] == "OBSERVED"
    assert stale["quality"] == "STALE"
    assert stale["items"] == [{"execution_state": "RUNNING", "health_state": "HEALTHY"}]


def test_projection_cache_exposes_only_bounded_collection_diagnostics():
    cache = docker_collector.ProjectionCache()
    observed_at = datetime(2026, 12, 21, tzinfo=UTC)
    cache.update([{"container_name": "fixture"}], observed_at, refresh_duration_ms=1234.5)

    snapshot = cache.snapshot(now=observed_at)

    assert snapshot["container_count"] == 1
    assert snapshot["refresh_duration_ms"] == 1234.5
    assert set(snapshot) == {
        "source",
        "quality",
        "observed_at",
        "age_seconds",
        "refresh_duration_ms",
        "refresh_in_progress",
        "refresh_attempt_duration_ms",
        "refresh_failures_total",
        "consecutive_refresh_failures",
        "last_refresh_error",
        "container_count",
        "items",
    }


def test_collector_not_ready_before_first_successful_snapshot():
    from threading import Thread
    from urllib.error import HTTPError
    from urllib.request import urlopen

    server = docker_collector.BoundedHTTPServer(("127.0.0.1", 0), docker_collector.Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        try:
            urlopen(f"http://127.0.0.1:{server.server_port}/ready", timeout=1)
        except HTTPError as error:
            assert error.code == 503
            assert json.load(error)["quality"] == "UNKNOWN"
        else:
            raise AssertionError("collector became ready before an observation")
        server.projection_cache.update([])
        with urlopen(f"http://127.0.0.1:{server.server_port}/ready", timeout=1) as response:
            assert response.status == 200
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_projection_refresh_uses_bounded_parallelism(monkeypatch):
    import threading
    import time

    active = 0
    maximum_active = 0
    lock = threading.Lock()

    def fake_get(path):
        nonlocal active, maximum_active
        if path.startswith("/containers/json"):
            return [{"Id": f"{index:064x}"} for index in range(20)]
        if path.endswith("/json"):
            with lock:
                active += 1
                maximum_active = max(maximum_active, active)
            time.sleep(0.01)
            with lock:
                active -= 1
            container_id = path.split("/")[2]
            return {
                "Id": container_id,
                "Name": f"/test-{int(container_id, 16)}",
                "Config": {"Image": "alpine:test", "Labels": {}},
                "State": {"Status": "exited"},
                "RestartCount": 0,
            }
        raise AssertionError("stopped test containers must not request stats")

    monkeypatch.setattr(docker_collector, "docker_get", fake_get)
    projected = docker_collector.get_projection()
    assert len(projected) == 20
    assert docker_collector.PROJECTION_WORKERS == 6
    assert maximum_active == docker_collector.PROJECTION_WORKERS


def test_projection_rejects_partial_container_snapshot(monkeypatch):
    def fake_get(path):
        if path.startswith("/containers/json"):
            return [{"Id": "a" * 64}, {"Id": "b" * 64}]
        if path.endswith("/json") and "/" + "b" * 64 + "/" in path:
            raise OSError("fixture inspect unavailable")
        if path.endswith("/json"):
            return {
                "Id": "a" * 64,
                "Name": "/fixture",
                "Config": {"Image": "fixture:test", "Labels": {}},
                "State": {"Status": "exited"},
                "RestartCount": 0,
            }
        raise AssertionError("stopped fixtures must not request stats")

    monkeypatch.setattr(docker_collector, "docker_get", fake_get)

    try:
        docker_collector.get_projection()
    except RuntimeError as error:
        assert str(error) == "docker_projection_incomplete"
    else:
        raise AssertionError("partial Docker snapshot was published")


class StopAfterWait:
    def __init__(self) -> None:
        self.stopped = False
        self.wait_seconds = None

    def is_set(self) -> bool:
        return self.stopped

    def wait(self, timeout: float) -> bool:
        self.wait_seconds = timeout
        self.stopped = True
        return True


def test_successful_refresh_waits_only_remaining_fixed_interval(monkeypatch):
    monotonic_values = iter((10.0, 14.0))
    monkeypatch.setattr(docker_collector.time, "monotonic", lambda: next(monotonic_values))
    monkeypatch.setattr(docker_collector, "refresh_projection", lambda _cache: None)
    stop_event = StopAfterWait()

    docker_collector.refresh_loop(docker_collector.ProjectionCache(), stop_event)

    assert stop_event.wait_seconds == 1.0


def test_projection_cache_reports_inflight_refresh_duration(monkeypatch):
    cache = docker_collector.ProjectionCache()
    cache.begin_refresh(10.0)
    monkeypatch.setattr(docker_collector.time, "monotonic", lambda: 12.5)

    snapshot = cache.snapshot()

    assert snapshot["source"] == "UNAVAILABLE"
    assert snapshot["refresh_in_progress"] is True
    assert snapshot["refresh_attempt_duration_ms"] == 2500.0
    cache.finish_refresh(2600.0)
    finished = cache.snapshot()
    assert finished["refresh_in_progress"] is False
    assert finished["refresh_attempt_duration_ms"] == 2600.0


def test_failed_refresh_keeps_bounded_retry_interval(monkeypatch):
    cache = docker_collector.ProjectionCache()

    def fail_refresh(_cache):
        raise OSError("fixture daemon unavailable with sensitive detail")

    monkeypatch.setattr(docker_collector, "refresh_projection", fail_refresh)
    stop_event = StopAfterWait()

    docker_collector.refresh_loop(cache, stop_event)

    assert stop_event.wait_seconds == docker_collector.REFRESH_INTERVAL_SECONDS
    snapshot = cache.snapshot()
    assert snapshot["refresh_failures_total"] == 1
    assert snapshot["consecutive_refresh_failures"] == 1
    assert snapshot["last_refresh_error"] == "TRANSPORT_ERROR"
    assert "sensitive detail" not in str(snapshot)


def test_successful_refresh_clears_consecutive_failure_diagnostics():
    cache = docker_collector.ProjectionCache()
    cache.record_refresh_failure(OSError("do not retain this text"))
    cache.update([])

    snapshot = cache.snapshot()

    assert snapshot["refresh_failures_total"] == 1
    assert snapshot["consecutive_refresh_failures"] == 0
    assert snapshot["last_refresh_error"] is None
