from __future__ import annotations

import http.client
import json
import threading

import pytest
from homepilot.services import docker_gateway

TOKEN = "test-only-gateway-token-with-more-than-32-bytes"
CONTAINER_ID = "0123456789abcdef0123456789abcdef01234567"


@pytest.fixture
def gateway(monkeypatch):
    monkeypatch.setattr(docker_gateway, "GATEWAY_TOKEN", TOKEN)
    calls: list[str] = []

    def fake_docker_get(path: str) -> bytes:
        calls.append(path)
        return b'{"ok":true}'

    monkeypatch.setattr(docker_gateway, "docker_get", fake_docker_get)
    server = docker_gateway.BoundedGatewayServer(("127.0.0.1", 0), docker_gateway.Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address, calls
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def request(
    address,
    path: str,
    *,
    method: str = "GET",
    token: str = TOKEN,
    body: bytes | None = None,
    headers=None,
):
    connection = http.client.HTTPConnection(*address, timeout=2)
    request_headers = {"Authorization": f"Bearer {token}"} if token else {}
    request_headers.update(headers or {})
    connection.request(method, path, body=body, headers=request_headers)
    response = connection.getresponse()
    result = response.status, response.read()
    connection.close()
    return result


@pytest.mark.parametrize(
    "path,expected",
    [
        ("/v1.41/containers/json?all=1&limit=200", "/containers/json?all=1&limit=200"),
        (
            f"/v1.41/containers/{CONTAINER_ID}/json",
            f"/containers/{CONTAINER_ID}/json",
        ),
        (
            f"/v1.41/containers/{CONTAINER_ID}/stats?stream=false",
            f"/containers/{CONTAINER_ID}/stats?stream=false",
        ),
    ],
)
def test_gateway_forwards_only_canonical_read_routes(gateway, path, expected):
    address, calls = gateway
    status, body = request(address, path)

    assert status == 200
    assert body == b'{"ok":true}'
    assert calls == [expected]


@pytest.mark.parametrize(
    "path",
    [
        "/v1.41/containers/json?all=1&limit=200&filters=%7B%7D",
        "/v1.41/containers/json?limit=200&all=1",
        f"/v1.41/containers/{CONTAINER_ID}/json?size=1",
        f"/v1.41/containers/{CONTAINER_ID}/start",
        f"/v1.41/containers/{CONTAINER_ID}/stats?stream=true",
        f"/v1.41/containers/{CONTAINER_ID}/../json",
        f"/v1.41/containers/%2e%2e/{CONTAINER_ID}/json",
        "http://daemon/v1.41/containers/json?all=1&limit=200",
    ],
)
def test_gateway_rejects_non_allowlisted_or_normalized_routes(gateway, path):
    address, calls = gateway

    status, _ = request(address, path)

    assert status == 404
    assert calls == []


def test_gateway_requires_token_and_get(gateway):
    address, calls = gateway

    unauthorized, _ = request(address, f"/v1.41/containers/{CONTAINER_ID}/json", token="wrong")
    forbidden, _ = request(address, f"/v1.41/containers/{CONTAINER_ID}/json", method="POST")

    assert unauthorized == 401
    assert forbidden == 405
    assert calls == []


def test_gateway_readiness_requires_usable_socket(monkeypatch, tmp_path):
    socket_path = tmp_path / "missing.sock"
    monkeypatch.setattr(docker_gateway, "SOCKET_PATH", str(socket_path))
    assert docker_gateway.socket_ready() is False

    socket_path.touch()
    assert docker_gateway.socket_ready() is False


def test_gateway_response_projection_removes_inspect_secrets_and_paths():
    raw = {
        "Id": CONTAINER_ID,
        "Name": "/safe-web",
        "Created": "2026-12-30T00:00:00Z",
        "Config": {
            "Image": "web:1",
            "Env": ["TOKEN=must-not-cross-gateway"],
            "Labels": {
                "com.docker.compose.project": "pilot",
                "com.docker.compose.service": "web",
                "private.credential": "must-not-cross-gateway",
            },
        },
        "HostConfig": {"Memory": 4096, "Binds": ["/private:/data"]},
        "State": {
            "Status": "running",
            "StartedAt": "2026-12-30T00:00:00Z",
            "Health": {"Status": "healthy", "Log": [{"Output": "secret"}]},
        },
        "RestartCount": 2,
    }

    projected = docker_gateway.project_docker_response(
        f"/containers/{CONTAINER_ID}/json", raw
    )
    serialized = json.dumps(projected)

    assert projected["Config"]["Labels"] == {
        "com.docker.compose.project": "pilot",
        "com.docker.compose.service": "web",
    }
    assert projected["State"]["Health"] == {"Status": "healthy"}
    assert "Env" not in serialized
    assert "Binds" not in serialized
    assert "private.credential" not in serialized
    assert "must-not-cross-gateway" not in serialized
    assert "secret" not in serialized


def test_gateway_preserves_missing_network_counters_as_unknown():
    projected = docker_gateway.project_docker_response(
        f"/containers/{CONTAINER_ID}/stats?stream=false",
        {"networks": {}, "cpu_stats": {}, "memory_stats": {}, "blkio_stats": {}},
    )

    assert projected["networks"]["aggregate"] == {"rx_bytes": None, "tx_bytes": None}


def test_gateway_aggregates_observed_network_counters():
    projected = docker_gateway.project_docker_response(
        f"/containers/{CONTAINER_ID}/stats?stream=false",
        {
            "networks": {
                "eth0": {"rx_bytes": 12, "tx_bytes": 34},
                "eth1": {"rx_bytes": 56, "tx_bytes": 78},
            }
        },
    )

    assert projected["networks"]["aggregate"] == {"rx_bytes": 68, "tx_bytes": 112}


@pytest.mark.parametrize(
    "headers",
    [
        {"Content-Length": "1"},
        {"Transfer-Encoding": "chunked"},
        {"Upgrade": "websocket", "Connection": "Upgrade"},
    ],
)
def test_gateway_rejects_request_bodies_and_protocol_upgrade(gateway, headers):
    address, calls = gateway

    status, _ = request(
        address,
        f"/v1.41/containers/{CONTAINER_ID}/json",
        # Keep the upgrade probe bodyless: Windows closes the socket with an
        # RST when the server rejects an upgrade while unread body bytes remain.
        body=None if "Upgrade" in headers else b"x",
        headers=headers,
    )

    assert status in {400, 413}
    assert calls == []


def test_gateway_returns_generic_error_without_daemon_details(gateway, monkeypatch):
    address, calls = gateway

    def fail(_path: str) -> bytes:
        raise RuntimeError("sensitive-daemon-detail")

    monkeypatch.setattr(docker_gateway, "docker_get", fail)
    status, body = request(address, f"/v1.41/containers/{CONTAINER_ID}/json")

    assert status == 503
    assert b"sensitive-daemon-detail" not in body
    assert calls == []
