#!/usr/bin/env python3
"""Unprivileged, loopback-only Ubuntu metric forwarder for HomePilot."""

from __future__ import annotations

import json
import os
import platform
import socket
import sys
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psutil

VERSION = "0.1.0"
ENDPOINT = os.environ.get(
    "HOMEPILOT_AGENT_ENDPOINT", "http://127.0.0.1:8094/internal/v1/host-agent/observations"
)
EXPECTED_ENDPOINT = "http://127.0.0.1:8094/internal/v1/host-agent/observations"
AGENT_ID = os.environ["HOMEPILOT_AGENT_ID"]
HOST_ID = os.environ["HOMEPILOT_AGENT_HOST_ID"]
INTERVAL = max(5, min(60, int(os.environ.get("HOMEPILOT_AGENT_INTERVAL_SECONDS", "5"))))
TOKEN_PATH = Path(os.environ["CREDENTIALS_DIRECTORY"]) / "agent-token"
STATE_PATH = Path(os.environ.get("HOMEPILOT_AGENT_STATE_FILE", "/var/lib/homepilot-agent/sequence"))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


def _sequence() -> int:
    try:
        current = int(STATE_PATH.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        current = 0
    next_value = current + 1
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_text(str(next_value), encoding="ascii")
    os.chmod(temporary, 0o600)
    temporary.replace(STATE_PATH)
    return next_value


def collect() -> dict:
    unsupported: dict[str, str] = {}
    memory = psutil.virtual_memory()
    swap = psutil.swap_memory()
    disk = psutil.disk_usage("/")
    disk_io = psutil.disk_io_counters()
    net = psutil.net_io_counters()
    try:
        loads = [float(value) for value in os.getloadavg()]
    except (AttributeError, OSError):
        loads = [None, None, None]
        unsupported["cpu_load_average"] = "load average is unsupported"
    try:
        temperature_values: dict[str, float | None] = {}
        for name, readings in psutil.sensors_temperatures(fahrenheit=False).items():
            for index, item in enumerate(readings[:8]):
                key = f"{name[:20]}-{index}"
                temperature_values[key] = float(item.current) if item.current is not None else None
        if not temperature_values:
            unsupported["temperatures_celsius"] = "temperature sensors are unavailable"
    except (AttributeError, OSError, NotImplementedError):
        temperature_values = {}
        unsupported["temperatures_celsius"] = "temperature sensors are unsupported"
    try:
        cpu = psutil.cpu_percent(interval=0.2)
        per_core = psutil.cpu_percent(interval=None, percpu=True)
    except (OSError, NotImplementedError):
        cpu = None
        per_core = []
        unsupported["cpu_percent"] = "CPU utilization is unavailable"
    boot_epoch = psutil.boot_time()
    if disk_io is None:
        unsupported["disk_io"] = "disk I/O counters are unavailable"
    if net is None:
        unsupported["network_io"] = "network counters are unavailable"
    try:
        cpu_model = next(
            (
                line.partition(":")[2].strip()
                for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
                if line.startswith("model name")
            ),
            None,
        )
    except OSError:
        cpu_model = None
        unsupported["cpu_model"] = "CPU model is unavailable"
    return {
        "observation_id": str(uuid4()),
        "agent_id": AGENT_ID,
        "host_id": HOST_ID,
        "source": "HOST_AGENT",
        "measured_at": datetime.now(UTC).isoformat(),
        "agent_version": VERSION,
        "sequence": _sequence(),
        "quality": "PARTIAL" if unsupported else "GOOD",
        "unsupported": unsupported,
        "host_name": socket.gethostname(),
        "os_name": f"{platform.system()} {platform.release()}",
        "kernel_version": os.uname().version,
        "cpu_model": cpu_model,
        "logical_cores": psutil.cpu_count(logical=True) or 1,
        "physical_cores": psutil.cpu_count(logical=False),
        "memory_total_bytes": memory.total,
        "memory_available_bytes": memory.available,
        "cpu_percent": cpu,
        "cpu_per_core_percent": per_core,
        "cpu_load_average": loads,
        "memory_used_bytes": memory.used,
        "memory_percent": memory.percent,
        "swap_total_bytes": swap.total,
        "swap_used_bytes": swap.used,
        "swap_percent": swap.percent,
        "disk_total_bytes": disk.total,
        "disk_used_bytes": disk.used,
        "disk_free_bytes": disk.free,
        "disk_percent": disk.percent,
        "disk_read_bytes": disk_io.read_bytes if disk_io else None,
        "disk_write_bytes": disk_io.write_bytes if disk_io else None,
        "network_bytes_sent": net.bytes_sent if net else None,
        "network_bytes_received": net.bytes_recv if net else None,
        "boot_time": datetime.fromtimestamp(boot_epoch, UTC).isoformat(),
        "uptime_seconds": max(0.0, time.time() - boot_epoch),
        "temperatures_celsius": temperature_values,
    }


def send(payload: dict) -> None:
    token = TOKEN_PATH.read_bytes().strip()
    if len(token) < 32:
        raise RuntimeError("agent credential is invalid")
    body = json.dumps(payload, separators=(",", ":")).encode()
    request = urllib.request.Request(
        ENDPOINT,
        data=body,
        headers={"Authorization": b"Bearer " + token, "Content-Type": "application/json"},
        method="POST",
    )
    opener = urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=3) as response:
            if response.status != 200:
                raise RuntimeError("ingestion was rejected")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"ingestion returned HTTP {exc.code}") from None


def main() -> int:
    if ENDPOINT != EXPECTED_ENDPOINT:
        print("agent endpoint must use the loopback HomePilot API", file=sys.stderr)
        return 2
    delay = 1
    while True:
        try:
            send(collect())
            delay = 1
        except (OSError, RuntimeError, ValueError, urllib.error.URLError) as exc:
            print(f"host-agent observation unavailable: {type(exc).__name__}", file=sys.stderr)
            time.sleep(delay)
            delay = min(30, delay * 2)
            continue
        time.sleep(INTERVAL)


if __name__ == "__main__":
    raise SystemExit(main())
