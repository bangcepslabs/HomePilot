import json
from datetime import UTC, datetime

from homepilot.services import docker_collector


def test_projection_drops_environment_mounts_and_unapproved_labels(monkeypatch):
    calls = []

    def fake_get(path):
        calls.append(path)
        if path == "/containers/json?all=0&limit=200":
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
    assert calls[0] == "/containers/json?all=0&limit=200"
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
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
