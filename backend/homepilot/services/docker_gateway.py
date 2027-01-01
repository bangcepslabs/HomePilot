"""Authenticated, fixed-route Docker Engine read proxy.

The gateway is a process boundary that limits which API calls the Collector can
request. It still owns a daemon-authorized Unix socket; compromise of this
gateway can therefore reach the Docker daemon and is not daemon-level auth.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import socket
import ssl
import stat
import threading
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, urlsplit

SOCKET_PATH = os.environ.get("DOCKER_SOCKET_PATH", "/var/run/docker.sock")
API_PREFIX = "/v1.41"
GATEWAY_TOKEN = os.environ.get("DOCKER_GATEWAY_TOKEN", "")
GATEWAY_BIND_HOST = os.environ.get("DOCKER_GATEWAY_BIND_HOST", "0.0.0.0")
GATEWAY_BIND_PORT = int(os.environ.get("DOCKER_GATEWAY_BIND_PORT", "8766"))
DAEMON_ENDPOINT = os.environ.get("DOCKER_GATEWAY_DAEMON_ENDPOINT", "")
DAEMON_CA_FILE = os.environ.get("DOCKER_GATEWAY_DAEMON_CA_FILE", "")
DAEMON_CERT_FILE = os.environ.get("DOCKER_GATEWAY_DAEMON_CERT_FILE", "")
DAEMON_KEY_FILE = os.environ.get("DOCKER_GATEWAY_DAEMON_KEY_FILE", "")
MAX_DOCKER_RESPONSE_BYTES = 8 * 1024 * 1024
CONTAINER_ID = re.compile(r"^[a-fA-F0-9]{12,64}$")
COMPOSE_PROJECT_LABEL = "com.docker.compose.project"
COMPOSE_SERVICE_LABEL = "com.docker.compose.service"
SAFE_LABEL_VALUE = re.compile(r"^[A-Za-z0-9_.-]{1,63}$")


class DockerSocketConnection(HTTPConnection):
    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect(SOCKET_PATH)


def daemon_tls_context(
    endpoint: str | None = None,
    ca_file: str | None = None,
    cert_file: str | None = None,
    key_file: str | None = None,
) -> tuple[str, int, ssl.SSLContext] | None:
    """Load a hostname-verified mTLS client for an explicitly configured daemon."""
    endpoint = DAEMON_ENDPOINT if endpoint is None else endpoint
    ca_file = DAEMON_CA_FILE if ca_file is None else ca_file
    cert_file = DAEMON_CERT_FILE if cert_file is None else cert_file
    key_file = DAEMON_KEY_FILE if key_file is None else key_file
    configured = (endpoint, ca_file, cert_file, key_file)
    if not any(configured):
        return None
    if not all(configured):
        raise ValueError("Docker daemon mTLS configuration is incomplete")
    try:
        parsed = urlsplit(endpoint)
        port = parsed.port or 443
    except ValueError as exc:
        raise ValueError("Docker daemon mTLS endpoint is invalid") from exc
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
        or not 1 <= port <= 65535
    ):
        raise ValueError("Docker daemon endpoint must be an HTTPS origin")
    opened: dict[str, int] = {}
    try:
        for label, value, private in (
            ("ca", ca_file, False),
            ("certificate", cert_file, False),
            ("private_key", key_file, True),
        ):
            opened[label] = _open_verified_tls_file(value, private=private)
        if os.name != "nt":
            if not os.path.isdir("/proc/self/fd"):
                raise ValueError("stable Docker daemon TLS descriptors are unavailable")
            ca_source = f"/proc/self/fd/{opened['ca']}"
            cert_source = f"/proc/self/fd/{opened['certificate']}"
            key_source = f"/proc/self/fd/{opened['private_key']}"
        else:
            ca_source, cert_source, key_source = ca_file, cert_file, key_file
        context = ssl.create_default_context(ssl.Purpose.SERVER_AUTH, cafile=ca_source)
        context.load_cert_chain(certfile=cert_source, keyfile=key_source)
    except (OSError, ssl.SSLError) as exc:
        raise ValueError("Docker daemon TLS material could not be loaded") from exc
    finally:
        for descriptor in opened.values():
            os.close(descriptor)
    return parsed.hostname, port, context


def _open_verified_tls_file(value: str, *, private: bool) -> int:
    descriptor: int | None = None
    try:
        before = os.lstat(value)
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("Docker daemon TLS material permissions are invalid")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(value, flags)
        after = os.fstat(descriptor)
    except ValueError:
        raise
    except OSError as exc:
        if descriptor is not None:
            os.close(descriptor)
        raise ValueError("Docker daemon TLS material is unavailable") from exc
    if (
        not stat.S_ISREG(before.st_mode)
        or not stat.S_ISREG(after.st_mode)
        or (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino)
        or after.st_size > 1_048_576
        or (private and os.name != "nt" and after.st_mode & (stat.S_IRWXG | stat.S_IRWXO))
        or (os.name != "nt" and after.st_mode & (stat.S_IWGRP | stat.S_IWOTH))
    ):
        os.close(descriptor)
        raise ValueError("Docker daemon TLS material permissions are invalid")
    assert descriptor is not None
    return descriptor


def allowed_path(raw_path: str) -> str | None:
    """Return a canonical daemon path for the three read operations in use."""
    if any(char in raw_path for char in ("%", "\\", "#", "\x00")):
        return None
    parsed = urlsplit(raw_path)
    if parsed.scheme or parsed.netloc or parsed.fragment or not parsed.path.startswith(API_PREFIX):
        return None
    daemon_path = parsed.path.removeprefix(API_PREFIX)
    if daemon_path == "/containers/json":
        if parse_qsl(parsed.query, keep_blank_values=True) == [("all", "1"), ("limit", "200")]:
            return "/containers/json?all=1&limit=200"
        return None
    match = re.fullmatch(r"/containers/([a-fA-F0-9]{12,64})/(json|stats)", daemon_path)
    if match is None:
        return None
    container_id, operation = match.groups()
    if operation == "json" and not parsed.query:
        return f"/containers/{container_id}/json"
    if operation == "stats" and parse_qsl(
        parsed.query, keep_blank_values=True
    ) == [("stream", "false")]:
        return f"/containers/{container_id}/stats?stream=false"
    return None


def docker_get(path: str) -> bytes:
    tls = daemon_tls_context()
    if tls is None:
        connection: HTTPConnection = DockerSocketConnection("localhost", timeout=5)
    else:
        host, port, context = tls
        connection = HTTPSConnection(host, port, context=context, timeout=5)
    try:
        connection.request("GET", API_PREFIX + path, headers={"Accept": "application/json"})
        response = connection.getresponse()
        body = response.read(MAX_DOCKER_RESPONSE_BYTES + 1)
        status = response.status
    finally:
        connection.close()
    if status != 200 or len(body) > MAX_DOCKER_RESPONSE_BYTES:
        raise RuntimeError("docker_api_unavailable")
    try:
        payload = json.loads(body)
        projected = project_docker_response(path, payload)
    except (TypeError, ValueError, KeyError) as exc:
        raise RuntimeError("docker_response_invalid") from exc
    return json.dumps(projected, separators=(",", ":")).encode("utf-8")


def _safe_counter(value):
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def _safe_object(value):
    return value if isinstance(value, dict) else {}


def project_docker_response(path: str, payload):
    """Keep only fields consumed by Collector; never relay raw Docker JSON."""
    if path == "/containers/json?all=1&limit=200":
        if not isinstance(payload, list) or len(payload) > 200:
            raise ValueError("docker_container_list_invalid")
        result = []
        for item in payload:
            container_id = _safe_object(item).get("Id")
            if not isinstance(container_id, str) or not CONTAINER_ID.fullmatch(container_id):
                raise ValueError("docker_container_id_invalid")
            result.append({"Id": container_id})
        return result

    match = re.fullmatch(r"/containers/([a-fA-F0-9]{12,64})/(json|stats)(?:\?stream=false)?", path)
    if match is None or not isinstance(payload, dict):
        raise ValueError("docker_response_route_invalid")
    container_id, operation = match.groups()
    if operation == "json":
        config = _safe_object(payload.get("Config"))
        state = _safe_object(payload.get("State"))
        health = _safe_object(state.get("Health"))
        labels = _safe_object(config.get("Labels"))
        safe_labels = {
            key: value
            for key in (COMPOSE_PROJECT_LABEL, COMPOSE_SERVICE_LABEL)
            if isinstance((value := labels.get(key)), str) and SAFE_LABEL_VALUE.fullmatch(value)
        }
        safe_health = {"Status": health["Status"]} if isinstance(health.get("Status"), str) else {}
        safe_state = {
            key: state[key]
            for key in ("Status", "StartedAt", "FinishedAt")
            if isinstance(state.get(key), str)
        }
        if safe_health:
            safe_state["Health"] = safe_health
        return {
            "Id": container_id,
            "Name": payload.get("Name") if isinstance(payload.get("Name"), str) else "",
            "Created": payload.get("Created") if isinstance(payload.get("Created"), str) else None,
            "Config": {
                "Image": config.get("Image") if isinstance(config.get("Image"), str) else None,
                "Labels": safe_labels,
            },
            "HostConfig": {
                "Memory": _safe_counter(_safe_object(payload.get("HostConfig")).get("Memory"))
            },
            "State": safe_state,
            "RestartCount": _safe_counter(payload.get("RestartCount")),
        }

    cpu = _safe_object(payload.get("cpu_stats"))
    cpu_usage = _safe_object(cpu.get("cpu_usage"))
    previous = _safe_object(payload.get("precpu_stats"))
    previous_usage = _safe_object(previous.get("cpu_usage"))
    memory = _safe_object(payload.get("memory_stats"))
    networks = _safe_object(payload.get("networks"))
    rx_values = [_safe_counter(_safe_object(value).get("rx_bytes")) for value in networks.values()]
    tx_values = [_safe_counter(_safe_object(value).get("tx_bytes")) for value in networks.values()]
    io_stats = _safe_object(payload.get("blkio_stats"))
    io_entries = io_stats.get("io_service_bytes_recursive") or []
    if not isinstance(io_entries, list):
        io_entries = []
    safe_io = [
        {"op": item["op"], "value": item["value"]}
        for item in io_entries
        if isinstance(item, dict)
        and item.get("op") in {"Read", "Write"}
        and _safe_counter(item.get("value")) is not None
    ]

    def total(values: list[int | None]) -> int | None:
        return sum(values) if values and all(value is not None for value in values) else None

    return {
        "cpu_stats": {
            "cpu_usage": {
                "total_usage": _safe_counter(cpu_usage.get("total_usage")),
                "percpu_usage": [
                    value
                    for value in cpu_usage.get("percpu_usage", [])
                    if _safe_counter(value) is not None
                ]
                if isinstance(cpu_usage.get("percpu_usage", []), list)
                else [],
            },
            "system_cpu_usage": _safe_counter(cpu.get("system_cpu_usage")),
        },
        "precpu_stats": {
            "cpu_usage": {
                "total_usage": _safe_counter(previous_usage.get("total_usage")),
                "percpu_usage": [
                    value
                    for value in previous_usage.get("percpu_usage", [])
                    if _safe_counter(value) is not None
                ]
                if isinstance(previous_usage.get("percpu_usage", []), list)
                else [],
            },
            "system_cpu_usage": _safe_counter(previous.get("system_cpu_usage")),
        },
        "memory_stats": {
            "usage": _safe_counter(memory.get("usage")),
            "limit": _safe_counter(memory.get("limit")),
        },
        "networks": {
            "aggregate": {
                "rx_bytes": total(rx_values),
                "tx_bytes": total(tx_values),
            }
        },
        "blkio_stats": {"io_service_bytes_recursive": safe_io},
    }


def socket_ready() -> bool:
    try:
        details = os.stat(SOCKET_PATH)
    except OSError:
        return False
    return stat.S_ISSOCK(details.st_mode) and os.access(SOCKET_PATH, os.R_OK | os.W_OK)


def daemon_ready() -> bool:
    """Check the configured daemon path without exposing daemon response details."""
    tls = daemon_tls_context()
    if tls is None:
        return socket_ready()
    try:
        payload = json.loads(docker_get("/containers/json?all=1&limit=200"))
    except (OSError, RuntimeError, ValueError, ssl.SSLError):
        return False
    return isinstance(payload, list) and daemon_authz_enforced(tls)


def daemon_authz_enforced(tls: tuple[str, int, ssl.SSLContext]) -> bool:
    """Require daemon AuthZ to reject a bodyless create request from this identity.

    Docker cannot create a container without an image in this request. If the AuthZ
    plugin is missing or permits the Collector subject, the daemon returns a
    different status and the Gateway stays unready.
    """
    host, port, context = tls
    connection = HTTPSConnection(host, port, context=context, timeout=5)
    try:
        connection.request(
            "POST",
            API_PREFIX + "/containers/create?name=homepilot-authz-boundary-probe",
            headers={"Accept": "application/json"},
        )
        response = connection.getresponse()
        body = response.read(8_192)
        return response.status == 403 and b"authorization" in body.lower()
    except (OSError, TimeoutError, HTTPException, ssl.SSLError):
        return False
    finally:
        connection.close()


class Handler(BaseHTTPRequestHandler):
    server_version = "HomePilotDockerGateway/1"

    def do_GET(self) -> None:
        if self.path == "/health":
            self._respond(200, b'{"status":"ok"}')
            return
        if self.path == "/ready":
            ready = len(GATEWAY_TOKEN) >= 32 and daemon_ready()
            body = (
                b'{"status":"ready"}'
                if ready
                else b'{"status":"not_ready"}'
            )
            self._respond(200 if ready else 503, body)
            return
        if self.headers.get("Upgrade") or "upgrade" in self.headers.get(
            "Connection", ""
        ).casefold():
            self._respond(400, b'{"error":"protocol_upgrade_forbidden"}')
            return
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length", "0") != "0":
            self._respond(413, b'{"error":"request_body_forbidden"}')
            return
        supplied = self.headers.get("Authorization", "").removeprefix("Bearer ")
        if len(GATEWAY_TOKEN) < 32 or not hmac.compare_digest(supplied, GATEWAY_TOKEN):
            self._respond(401, b'{"error":"unauthorized"}')
            return
        canonical = allowed_path(self.path)
        if canonical is None:
            self._respond(404, b'{"error":"not_found"}')
            return
        try:
            body = docker_get(canonical)
        except (OSError, RuntimeError, ValueError):
            self._respond(503, b'{"error":"docker_api_unavailable"}')
            return
        self._respond(200, body)

    def do_POST(self) -> None:
        self._method_not_allowed()

    def do_PUT(self) -> None:
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        self._method_not_allowed()

    def do_DELETE(self) -> None:
        self._method_not_allowed()

    def do_OPTIONS(self) -> None:
        self._method_not_allowed()

    def do_HEAD(self) -> None:
        self._method_not_allowed()

    def do_TRACE(self) -> None:
        self._method_not_allowed()

    def _method_not_allowed(self) -> None:
        self._respond(405, b'{"error":"method_not_allowed"}')

    def _respond(self, status: int, body: bytes, *, content_type: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format: str, *_args: object) -> None:
        return


class BoundedGatewayServer(ThreadingHTTPServer):
    request_queue_size = 8

    def __init__(self, address, handler):
        self._slots = threading.BoundedSemaphore(8)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(5)
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def main() -> None:
    if len(GATEWAY_TOKEN) < 32:
        raise RuntimeError("docker gateway token must contain at least 32 characters")
    # Validate all configured TLS files before the profile accepts requests.
    if daemon_tls_context() is None and not (
        os.getenv("DOCKER_GATEWAY_ALLOW_UNIX_SOCKET_FOR_TESTS") == "1"
        and os.getenv("GITHUB_ACTIONS") == "true"
    ):
        raise RuntimeError("Docker Gateway requires daemon mTLS outside GitHub integration tests")
    server = BoundedGatewayServer((GATEWAY_BIND_HOST, GATEWAY_BIND_PORT), Handler)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
