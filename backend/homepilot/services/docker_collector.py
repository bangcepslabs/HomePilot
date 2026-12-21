"""Narrow Docker Engine projection service.

This service is run only by the opt-in docker-collector Compose profile. It is the
only HomePilot process that can access the Docker socket; it never returns inspect
payloads or labels other than two Compose identity labels.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import socket
import threading
from datetime import UTC, datetime
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

from homepilot.services.adapters import parse_docker_container, parse_docker_stats

SOCKET_PATH = os.environ.get("DOCKER_SOCKET_PATH", "/var/run/docker.sock")
API_PREFIX = "/v1.41"
MAX_CONTAINERS = 200
ID_PATTERN = re.compile(r"^[a-fA-F0-9]{12,64}$")
COMPOSE_PROJECT = "com.docker.compose.project"
COMPOSE_SERVICE = "com.docker.compose.service"
COLLECTOR_TOKEN = os.environ.get("DOCKER_COLLECTOR_TOKEN", "")
COLLECTOR_BIND_HOST = os.environ.get("DOCKER_COLLECTOR_BIND_HOST", "0.0.0.0")
COLLECTOR_BIND_PORT = int(os.environ.get("DOCKER_COLLECTOR_BIND_PORT", "8765"))


class DockerSocketConnection(HTTPConnection):
    def connect(self) -> None:
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect(SOCKET_PATH)


def docker_get(path: str):
    connection = DockerSocketConnection("localhost", timeout=5)
    connection.request("GET", API_PREFIX + path, headers={"Accept": "application/json"})
    response = connection.getresponse()
    body = response.read(8 * 1024 * 1024 + 1)
    status = response.status
    connection.close()
    if status != 200 or len(body) > 8 * 1024 * 1024:
        raise RuntimeError("docker_api_unavailable")
    return json.loads(body)


def safe_projection(summary: dict) -> dict:
    container_id = str(summary.get("Id", ""))
    if not ID_PATTERN.fullmatch(container_id):
        raise ValueError("invalid_container_id")
    inspect = docker_get(f"/containers/{quote(container_id, safe='')}/json")
    labels = (inspect.get("Config") or {}).get("Labels") or {}
    source = dict(inspect)
    source["Names"] = [inspect.get("Name", "")]
    item = parse_docker_container(source)
    if item["execution_state"] == "RUNNING":
        stats = parse_docker_stats(
            docker_get(f"/containers/{quote(container_id, safe='')}/stats?stream=false")
        )
        item["metrics_state"] = "OBSERVED"
    else:
        stats = {
            "cpu_percent": None,
            "memory_usage_bytes": None,
            "memory_limit_bytes": None,
            "network_rx_bytes": None,
            "network_tx_bytes": None,
            "block_read_bytes": None,
            "block_write_bytes": None,
        }
        item["metrics_state"] = "NOT_RUNNING"
        item["quality"] = "PARTIAL"
        item["quality_reason"] = "container is not running; runtime metrics are unavailable"
    # Never forward arbitrary labels, environment, mounts, command, paths, ports,
    # health log text, image IDs or the original inspect/list structures.
    item.update(stats)
    item["compose_project"] = _safe_text(labels.get(COMPOSE_PROJECT))
    item["compose_service"] = _safe_text(labels.get(COMPOSE_SERVICE))
    stable_parts = (item["compose_project"], item["compose_service"])
    logical_key = "/".join(part for part in stable_parts if part)
    if not logical_key:
        logical_key = item["container_name"] or container_id[:12]
    item["logical_service_id"] = "docker-" + hashlib.sha256(logical_key.encode()).hexdigest()[:24]
    item["container_id"] = container_id[:12]
    item["source"] = "DOCKER_COLLECTOR"
    item["quality"] = "OBSERVED"
    return item


def _safe_text(value) -> str | None:
    if not isinstance(value, str):
        return None
    # Labels can contain path-like or credential data. Compose identifiers are
    # deliberately restricted to a small portable character set.
    value = value.strip()
    if not value or len(value) > 63 or not re.fullmatch(r"[A-Za-z0-9_.-]+", value):
        return None
    return value


def get_projection() -> list[dict]:
    containers = docker_get("/containers/json?all=1&limit=200")
    if not isinstance(containers, list) or len(containers) > MAX_CONTAINERS:
        raise RuntimeError("docker_response_limit")
    result = []
    for item in containers:
        try:
            result.append(safe_projection(item))
        except (KeyError, TypeError, ValueError, RuntimeError, OSError):
            # Fail closed for an individual record; no raw API details are logged.
            continue
    return result


class Handler(BaseHTTPRequestHandler):
    server_version = "HomePilotDockerProjection/1"

    def do_GET(self):
        if self.path == "/health":
            self._respond(200, {"status": "ok"})
        elif self.path == "/v1/containers":
            provided = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if len(COLLECTOR_TOKEN) < 32 or not hmac.compare_digest(provided, COLLECTOR_TOKEN):
                self._respond(401, {"error": "unauthorized"})
                return
            try:
                self._respond(200, {"source": "DOCKER_COLLECTOR", "items": get_projection()})
            except Exception:
                self._respond(503, {"source": "UNAVAILABLE", "quality": "NOT_CONFIGURED"})
        else:
            self._respond(404, {"error": "not_found"})

    def do_POST(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_PUT(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_DELETE(self):
        self._respond(405, {"error": "method_not_allowed"})

    def _respond(self, status: int, value: dict):
        body = json.dumps(value, separators=(",", ":"), default=_json_default).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, _format, *_args):
        return


def _json_default(value):
    if isinstance(value, datetime):
        normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        return normalized.isoformat()
    raise TypeError("unsupported_json_value")


def main():
    BoundedHTTPServer((COLLECTOR_BIND_HOST, COLLECTOR_BIND_PORT), Handler).serve_forever()


class BoundedHTTPServer(ThreadingHTTPServer):
    """Bound unauthenticated request threads and idle socket lifetime."""

    request_queue_size = 16

    def __init__(self, server_address, request_handler):
        self._request_slots = threading.BoundedSemaphore(16)
        super().__init__(server_address, request_handler)

    def process_request(self, request, client_address):
        if not self._request_slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._request_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            request.settimeout(5)
            super().process_request_thread(request, client_address)
        finally:
            self._request_slots.release()


if __name__ == "__main__":
    main()
