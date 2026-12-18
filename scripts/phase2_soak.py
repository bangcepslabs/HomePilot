"""Run a 15-minute HomePilot service-load soak against an isolated Docker Compose app."""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import math
import re
import statistics
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path


def now_utc() -> datetime:
    return datetime.now(UTC)


def percentile(values: list[float], percent: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[math.ceil(percent * len(ordered)) - 1]


class API:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.cookies = http.cookiejar.CookieJar()
        self.client = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies))
        self.call(
            "POST",
            "/api/v1/auth/login",
            {
                "username": username,
                "password": password,
            },
            origin=self.base_url,
        )

    def call(self, method: str, path: str, payload: dict | None = None, origin: str | None = None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if origin:
            headers["Origin"] = origin
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        started = time.perf_counter()
        with self.client.open(request, timeout=5) as response:
            body = response.read(1024 * 1024)
            elapsed = (time.perf_counter() - started) * 1000
            decoded = json.loads(body) if body else None
            return response.status, decoded, elapsed


def bytes_from_size(value: str) -> int:
    match = re.fullmatch(r"\s*([0-9.]+)\s*(B|KiB|MiB|GiB|KB|MB|GB)\s*", value)
    if not match:
        raise ValueError(f"Unsupported Docker memory format: {value!r}")
    amount = float(match.group(1))
    multiplier = {
        "B": 1,
        "KiB": 1024,
        "MiB": 1024**2,
        "GiB": 1024**3,
        "KB": 1000,
        "MB": 1000**2,
        "GB": 1000**3,
    }[match.group(2)]
    return round(amount * multiplier)


def docker_usage(container: str) -> tuple[float, int]:
    output = subprocess.check_output(
        ["docker", "stats", "--no-stream", "--format", "{{json .}}", container],
        text=True,
        encoding="utf-8",
        timeout=10,
    )
    values = json.loads(output)
    return float(values["CPUPerc"].rstrip("%")), bytes_from_size(values["MemUsage"].split("/")[0])


def add_services(api: API, count: int, host: str, start_index: int) -> list[tuple[str, datetime]]:
    created = []
    for index in range(start_index, start_index + count):
        service_id = f"soak-{index:02d}"
        _, body, _ = api.call(
            "POST",
            "/api/v1/services",
            {
                "id": service_id,
                "name": f"Isolated soak {index:02d}",
                "service_type": "HTTP",
                "adapter_type": "HTTP",
                "host_id": "phase2-isolated-test",
                "target_url": f"http://{host}:8080/health",
                "check_interval_seconds": 30,
                "timeout_seconds": 3,
                "failure_threshold": 3,
                "recovery_threshold": 2,
                "enabled": True,
            },
            origin=api.base_url,
        )
        if body["id"] != service_id:
            raise RuntimeError("Service registry response mismatch")
        created.append((service_id, now_utc()))
    return created


def disable_services(api: API, services: list[tuple[str, datetime]]) -> None:
    for service_id, _ in services:
        _, body, _ = api.call(
            "PATCH", f"/api/v1/services/{service_id}", {"enabled": False}, origin=api.base_url
        )
        if body["enabled"]:
            raise RuntimeError(f"Failed to deactivate {service_id}")


def health_history(api: API, service_id: str, started: datetime, ended: datetime) -> list[dict]:
    query = urllib.parse.urlencode(
        {
            "start": started.isoformat(),
            "end": ended.isoformat(),
            "limit": "500",
        }
    )
    return api.call("GET", f"/api/v1/services/{service_id}/history?{query}")[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8094")
    parser.add_argument("--username", required=True)
    parser.add_argument("--password", required=True)
    parser.add_argument("--container", default="homepilot-phase2-app-1")
    parser.add_argument("--fixture-host", default="phase2-health-fixture")
    parser.add_argument("--duration-seconds", type=int, default=900)
    parser.add_argument("--start-index", type=int, default=0)
    parser.add_argument("--output", default="data/phase2-soak.json")
    args = parser.parse_args()
    if args.duration_seconds < 90:
        raise SystemExit("Duration must be at least 90 seconds")
    stages = [5, 10, 30]
    stage_duration = args.duration_seconds // len(stages)
    api = API(args.url, args.username, args.password)
    _, ready, _ = api.call("GET", "/ready")
    if ready.get("status") != "ready":
        raise RuntimeError("HomePilot is not ready")

    cpu_samples: list[float] = []
    ram_samples: list[int] = []
    endpoint_ms: list[float] = []
    stage_data = []
    all_services: list[tuple[str, datetime]] = []
    index = args.start_index
    started = now_utc()
    status_start = api.call("GET", "/api/v1/system/status")[1]
    for count in stages:
        if all_services:
            disable_services(api, all_services)
        active = add_services(api, count, args.fixture_host, index)
        index += count
        all_services.extend(active)
        stage_started = now_utc()
        deadline = time.monotonic() + stage_duration
        stage_cpu, stage_ram, stage_api = [], [], []
        stage_status = api.call("GET", "/api/v1/system/status")[1]
        while time.monotonic() < deadline:
            try:
                cpu, ram = docker_usage(args.container)
                stage_cpu.append(cpu)
                stage_ram.append(ram)
                cpu_samples.append(cpu)
                ram_samples.append(ram)
                _, _, elapsed = api.call("GET", "/api/v1/services/summary")
                stage_api.append(elapsed)
                endpoint_ms.append(elapsed)
            except (OSError, ValueError, urllib.error.URLError, subprocess.SubprocessError) as exc:
                raise RuntimeError(f"Soak sample failed: {type(exc).__name__}") from exc
            time.sleep(min(2, max(0, deadline - time.monotonic())))
        stage_ended = now_utc()
        checks = []
        for service_id, registered_at in active:
            rows = health_history(api, service_id, registered_at, stage_ended)
            actual = len(rows)
            duration = max(0, (stage_ended - registered_at).total_seconds())
            expected = max(1, math.floor(max(0, duration - 5) / 30) + 1)
            timestamps = [row["checked_at"] for row in rows]
            duplicates = len(timestamps) - len(set(timestamps))
            checks.append(
                {
                    "service_id": service_id,
                    "expected_checks_minimum": expected,
                    "observed_checks": actual,
                    "missing_checks": max(0, expected - actual),
                    "duplicate_checks": duplicates,
                    "failed_checks": sum(
                        row["http_status"] is None or not 200 <= row["http_status"] < 300
                        for row in rows
                    ),
                    "non_healthy_state_checks": sum(row["result"] != "HEALTHY" for row in rows),
                }
            )
        stage_data.append(
            {
                "configured_services": count,
                "started_at_utc": stage_started.isoformat(),
                "ended_at_utc": stage_ended.isoformat(),
                "duration_seconds": round((stage_ended - stage_started).total_seconds(), 2),
                "cpu_average_percent": statistics.fmean(stage_cpu) if stage_cpu else None,
                "cpu_max_percent": max(stage_cpu, default=None),
                "ram_average_bytes": round(statistics.fmean(stage_ram)) if stage_ram else None,
                "ram_max_bytes": max(stage_ram, default=None),
                "api_summary_average_ms": statistics.fmean(stage_api) if stage_api else None,
                "api_summary_p95_ms": percentile(stage_api, 0.95),
                "samples": len(stage_cpu),
                "checks": checks,
                "missing_check_total": sum(item["missing_checks"] for item in checks),
                "duplicate_check_total": sum(item["duplicate_checks"] for item in checks),
                "initial_database_bytes": stage_status["database_size_bytes"],
                "final_database_bytes": api.call("GET", "/api/v1/system/status")[1][
                    "database_size_bytes"
                ],
            }
        )

    ended = now_utc()
    status_end = api.call("GET", "/api/v1/system/status")[1]
    usage = (
        subprocess.check_output(
            [
                "docker",
                "inspect",
                "--format",
                "{{.RestartCount}} {{.State.OOMKilled}} {{.State.Status}}",
                args.container,
            ],
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        .strip()
        .split()
    )
    event_page = api.call("GET", "/api/v1/events?limit=500")[1]
    fingerprints = [
        (
            item["service_id"],
            item["event_type"],
            item["previous_state"],
            item["new_state"],
            item["source"],
            item["error_type"],
        )
        for item in event_page["items"]
    ]
    event_duplicates = len(fingerprints) - len(set(fingerprints))
    logs = subprocess.check_output(
        ["docker", "logs", "--since", started.isoformat(), args.container],
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        stderr=subprocess.STDOUT,
    )
    collector_errors = sum(
        marker in line
        for line in logs.splitlines()
        for marker in (
            "host collection failed",
            "metric persistence failed",
            "service observation failed",
            "service monitor loop failed",
        )
    )
    db_start_total = status_start["database_size_bytes"] + status_start["database_wal_size_bytes"]
    db_end_total = status_end["database_size_bytes"] + status_end["database_wal_size_bytes"]
    growth_15m = max(0, db_end_total - db_start_total)
    result = {
        "started_at_utc": started.isoformat(),
        "ended_at_utc": ended.isoformat(),
        "duration_seconds": round((ended - started).total_seconds(), 2),
        "collection_interval_seconds": 5,
        "health_check_interval_seconds": 30,
        "configured_load_stages": stage_data,
        "overall": {
            "cpu_average_percent": statistics.fmean(cpu_samples) if cpu_samples else None,
            "cpu_max_percent": max(cpu_samples, default=None),
            "ram_average_bytes": round(statistics.fmean(ram_samples)) if ram_samples else None,
            "ram_max_bytes": max(ram_samples, default=None),
            "api_summary_average_ms": statistics.fmean(endpoint_ms) if endpoint_ms else None,
            "api_summary_p95_ms": percentile(endpoint_ms, 0.95),
            "database_start_bytes": status_start["database_size_bytes"],
            "database_end_bytes": status_end["database_size_bytes"],
            "database_growth_bytes": status_end["database_size_bytes"]
            - status_start["database_size_bytes"],
            "database_wal_start_bytes": status_start["database_wal_size_bytes"],
            "database_growth_db_plus_wal_bytes": db_end_total - db_start_total,
            "sqlite_wal_end_bytes": status_end["database_wal_size_bytes"],
            "sample_count": len(cpu_samples),
            "container_restart_count": int(usage[0]),
            "container_oom_killed": usage[1].lower() == "true",
            "container_state": usage[2],
            "event_count": event_page["total"],
            "duplicate_event_count": event_duplicates,
            "collector_error_count": collector_errors,
            "estimated_db_plus_wal_growth_bytes_per_day": round(growth_15m * 96),
            "estimated_db_plus_wal_growth_bytes_per_7_days": round(growth_15m * 96 * 7),
            "estimated_db_plus_wal_growth_bytes_per_30_days": round(growth_15m * 96 * 30),
        },
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result["overall"], indent=2))
    print(f"Evidence saved: {output}")


if __name__ == "__main__":
    main()
