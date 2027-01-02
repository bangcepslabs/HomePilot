"""Narrow Docker Engine projection service.

This service is run only by the opt-in docker-collector Compose profile. It talks
to the authenticated Docker Gateway and has no Docker socket mount. It never
returns inspect payloads or labels other than two Compose identity labels.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote

from homepilot.services.adapters import parse_docker_container, parse_docker_stats

API_PREFIX = "/v1.41"
MAX_CONTAINERS = 200
# Each running container needs sequential inspect + stats requests. Six workers
# leave Gateway slots available for health checks and other bounded reads.
# Partial snapshots are rejected rather than published as observed.
PROJECTION_WORKERS = 6
REFRESH_INTERVAL_SECONDS = 5
STALE_AFTER_SECONDS = 15
ID_PATTERN = re.compile(r"^[a-fA-F0-9]{12,64}$")
COMPOSE_PROJECT = "com.docker.compose.project"
COMPOSE_SERVICE = "com.docker.compose.service"
COLLECTOR_TOKEN = os.environ.get("DOCKER_COLLECTOR_TOKEN", "")
GATEWAY_HOST = os.environ.get("DOCKER_GATEWAY_HOST", "127.0.0.1")
GATEWAY_PORT = int(os.environ.get("DOCKER_GATEWAY_PORT", "8766"))
GATEWAY_TOKEN = os.environ.get("DOCKER_GATEWAY_TOKEN", "")
COLLECTOR_BIND_HOST = os.environ.get("DOCKER_COLLECTOR_BIND_HOST", "0.0.0.0")
COLLECTOR_BIND_PORT = int(os.environ.get("DOCKER_COLLECTOR_BIND_PORT", "8765"))


def docker_get(path: str):
    if len(GATEWAY_TOKEN) < 32:
        raise RuntimeError("docker_gateway_unavailable")
    connection = HTTPConnection(GATEWAY_HOST, GATEWAY_PORT, timeout=5)
    connection.request(
        "GET",
        API_PREFIX + path,
        headers={"Accept": "application/json", "Authorization": f"Bearer {GATEWAY_TOKEN}"},
    )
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

    def project(item: dict) -> dict | None:
        try:
            return safe_projection(item)
        except (KeyError, TypeError, ValueError, RuntimeError, OSError):
            # Fail closed for an individual record; no raw API details are logged.
            return None

    with ThreadPoolExecutor(max_workers=PROJECTION_WORKERS) as executor:
        projected = list(executor.map(project, containers))
    if any(item is None for item in projected):
        raise RuntimeError("docker_projection_incomplete")
    return projected


class ProjectionCache:
    """Atomic last-successful projection shared by fast HTTP reads."""

    def __init__(self):
        self._lock = threading.Lock()
        self._items: list[dict] | None = None
        self._observed_at: datetime | None = None
        self._refresh_duration_ms: float | None = None
        self._refresh_in_progress = False
        self._refresh_attempt_started_monotonic: float | None = None
        self._refresh_attempt_duration_ms: float | None = None
        self._refresh_failures_total = 0
        self._consecutive_refresh_failures = 0
        self._last_refresh_error = None

    def begin_refresh(self, started_monotonic: float) -> None:
        with self._lock:
            self._refresh_in_progress = True
            self._refresh_attempt_started_monotonic = started_monotonic

    def finish_refresh(self, duration_ms: float) -> None:
        with self._lock:
            self._refresh_in_progress = False
            self._refresh_attempt_started_monotonic = None
            self._refresh_attempt_duration_ms = duration_ms

    def update(
        self,
        items: list[dict],
        observed_at: datetime | None = None,
        refresh_duration_ms: float | None = None,
    ) -> None:
        with self._lock:
            self._items = [dict(item) for item in items]
            self._observed_at = observed_at or datetime.now(UTC)
            self._refresh_duration_ms = refresh_duration_ms
            self._consecutive_refresh_failures = 0
            self._last_refresh_error = None

    def record_refresh_failure(self, error: Exception) -> None:
        """Keep bounded diagnostics without retaining exception text or request data."""
        if isinstance(error, TimeoutError):
            category = "TIMEOUT"
        elif isinstance(error, OSError):
            category = "TRANSPORT_ERROR"
        elif isinstance(error, RuntimeError):
            category = "PROJECTION_ERROR"
        else:
            category = "INTERNAL_ERROR"
        with self._lock:
            self._refresh_failures_total += 1
            self._consecutive_refresh_failures += 1
            self._last_refresh_error = category

    def snapshot(self, now: datetime | None = None) -> dict:
        checked_at = now or datetime.now(UTC)
        with self._lock:
            items = None if self._items is None else [dict(item) for item in self._items]
            observed_at = self._observed_at
            refresh_duration_ms = self._refresh_duration_ms
            refresh_failures_total = self._refresh_failures_total
            consecutive_refresh_failures = self._consecutive_refresh_failures
            last_refresh_error = self._last_refresh_error
            refresh_in_progress = self._refresh_in_progress
            attempt_started = self._refresh_attempt_started_monotonic
            refresh_attempt_duration_ms = self._refresh_attempt_duration_ms

        if refresh_in_progress and attempt_started is not None:
            refresh_attempt_duration_ms = round(
                max(0.0, time.monotonic() - attempt_started) * 1000, 3
            )

        if items is None or observed_at is None:
            return {
                "source": "UNAVAILABLE",
                "quality": "UNKNOWN",
                "observed_at": None,
                "age_seconds": None,
                "refresh_duration_ms": None,
                "refresh_in_progress": refresh_in_progress,
                "refresh_attempt_duration_ms": refresh_attempt_duration_ms,
                "refresh_failures_total": refresh_failures_total,
                "consecutive_refresh_failures": consecutive_refresh_failures,
                "last_refresh_error": last_refresh_error,
                "container_count": 0,
                "items": [],
            }

        age_seconds = max(0.0, (checked_at - observed_at).total_seconds())
        quality = "STALE" if age_seconds > STALE_AFTER_SECONDS else "OBSERVED"
        return {
            "source": "DOCKER_COLLECTOR",
            "quality": quality,
            "observed_at": observed_at,
            "age_seconds": round(age_seconds, 3),
            "refresh_duration_ms": refresh_duration_ms,
            "refresh_in_progress": refresh_in_progress,
            "refresh_attempt_duration_ms": refresh_attempt_duration_ms,
            "refresh_failures_total": refresh_failures_total,
            "consecutive_refresh_failures": consecutive_refresh_failures,
            "last_refresh_error": last_refresh_error,
            "container_count": len(items),
            "items": items,
        }


def refresh_projection(cache: ProjectionCache) -> None:
    started = time.perf_counter()
    items = get_projection()
    cache.update(items, refresh_duration_ms=round((time.perf_counter() - started) * 1000, 3))


def refresh_loop(cache: ProjectionCache, stop_event: threading.Event) -> None:
    while not stop_event.is_set():
        refresh_started = time.monotonic()
        refreshed = False
        cache.begin_refresh(refresh_started)
        try:
            refresh_projection(cache)
            refreshed = True
        except Exception as error:
            # Preserve the last observation. snapshot() marks it STALE by age.
            cache.record_refresh_failure(error)
        finally:
            refresh_finished = time.monotonic()
            cache.finish_refresh(max(0.0, refresh_finished - refresh_started) * 1000)
        # Keep successful refreshes on a fixed cadence. Sleeping a full interval
        # after a slow Docker round-trip needlessly makes the cached projection stale.
        # Failed refreshes retain the bounded retry delay to avoid hammering a daemon.
        delay = REFRESH_INTERVAL_SECONDS
        if refreshed:
            delay = max(0.0, REFRESH_INTERVAL_SECONDS - (refresh_finished - refresh_started))
        stop_event.wait(delay)


class Handler(BaseHTTPRequestHandler):
    server_version = "HomePilotDockerProjection/1"

    def do_GET(self):
        connection_header = self.headers.get("Connection", "").casefold()
        if self.headers.get("Upgrade") or "upgrade" in connection_header:
            self._respond(400, {"error": "protocol_upgrade_forbidden"})
            return
        if self.path == "/health":
            self._respond(200, {"status": "ok"})
        elif self.path == "/ready":
            snapshot = self.server.projection_cache.snapshot()
            if snapshot["quality"] == "OBSERVED":
                self._respond(
                    200,
                    {
                        "status": "ready",
                        "observed_at": snapshot["observed_at"],
                        "age_seconds": snapshot["age_seconds"],
                        "refresh_duration_ms": snapshot["refresh_duration_ms"],
                        "container_count": snapshot["container_count"],
                    },
                )
            else:
                self._respond(503, {"status": "not_ready", "quality": snapshot["quality"]})
        elif self.path == "/v1/containers":
            provided = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if len(COLLECTOR_TOKEN) < 32 or not hmac.compare_digest(provided, COLLECTOR_TOKEN):
                self._respond(401, {"error": "unauthorized"})
                return
            self._respond(200, self.server.projection_cache.snapshot())
        else:
            self._respond(404, {"error": "not_found"})

    def do_POST(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_PUT(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_DELETE(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_PATCH(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_OPTIONS(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_HEAD(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_TRACE(self):
        self._respond(405, {"error": "method_not_allowed"})

    def do_CONNECT(self):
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
    server = BoundedHTTPServer((COLLECTOR_BIND_HOST, COLLECTOR_BIND_PORT), Handler)
    stop_event = threading.Event()
    refresh_thread = threading.Thread(
        target=refresh_loop, args=(server.projection_cache, stop_event), daemon=True
    )
    refresh_thread.start()
    try:
        server.serve_forever()
    finally:
        stop_event.set()
        server.server_close()
        refresh_thread.join(timeout=REFRESH_INTERVAL_SECONDS + 1)


class BoundedHTTPServer(ThreadingHTTPServer):
    """Bound unauthenticated request threads and idle socket lifetime."""

    request_queue_size = 16

    def __init__(self, server_address, request_handler):
        self._request_slots = threading.BoundedSemaphore(16)
        self.projection_cache = ProjectionCache()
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
