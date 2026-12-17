"""Collect a bounded HomePilot Docker/SQLite soak report without changing other services."""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def docker(*args: str) -> str:
    result = subprocess.run(
        ["docker", *args], check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return result.stdout.strip()


def human_bytes(value: str) -> int:
    match = re.fullmatch(r"\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)\s*", value)
    if match is None:
        raise ValueError(f"unrecognized Docker byte count: {value!r}")
    number, unit = match.groups()
    factors = {
        "B": 1,
        "kB": 1000,
        "MB": 1000**2,
        "GB": 1000**3,
        "KiB": 1024,
        "MiB": 1024**2,
        "GiB": 1024**3,
    }
    return int(float(number) * factors[unit])


def db_state(container: str) -> dict[str, object]:
    source = (
        "import json,os,sqlite3; p='/data/homepilot.db'; "
        "c=sqlite3.connect(p); "
        "rows=c.execute('select measured_at from host_metrics order by measured_at').fetchall(); "
        "d=c.execute('select count(*) from (select host_id, measured_at, count(*) n "
        "from host_metrics group by host_id, measured_at having n>1)').fetchone()[0]; "
        "print(json.dumps({'db_bytes':os.path.getsize(p) if os.path.exists(p) else 0, "
        "'wal_bytes':os.path.getsize(p+'-wal') if os.path.exists(p+'-wal') else 0, "
        "'rows':[r[0] for r in rows], 'duplicate_timestamps':d}))"
    )
    return json.loads(docker("exec", container, "python", "-c", source))


def api_sample(url: str) -> tuple[int | None, float]:
    started = time.perf_counter()
    try:
        with urlopen(url, timeout=8) as response:
            return response.status, (time.perf_counter() - started) * 1000
    except HTTPError as exc:
        return exc.code, (time.perf_counter() - started) * 1000
    except (TimeoutError, URLError, OSError):
        return None, (time.perf_counter() - started) * 1000


def percentile95(values: list[float]) -> float | None:
    if not values:
        return None
    return sorted(values)[math.ceil(0.95 * len(values)) - 1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--container", default="homepilot-soak-app-1")
    parser.add_argument("--base-url", default="http://127.0.0.1:8093")
    parser.add_argument("--duration-seconds", type=int, default=930)
    parser.add_argument("--sample-seconds", type=int, default=10)
    parser.add_argument("--retention-days", type=int, default=7)
    parser.add_argument("--output", type=Path, default=Path("data/phase1-soak-result.json"))
    args = parser.parse_args()

    start_utc = datetime.now(UTC)
    start_monotonic = time.monotonic()
    baseline = db_state(args.container)
    metrics: list[dict[str, object]] = []
    latencies = {"/health": [], "/ready": []}
    api_failures = {"/health": 0, "/ready": 0}
    sample_deadline = start_monotonic
    while time.monotonic() - start_monotonic < args.duration_seconds:
        now = datetime.now(UTC)
        try:
            stats = json.loads(
                docker("stats", "--no-stream", "--format", "{{json .}}", args.container)
            )
            cpu = float(stats["CPUPerc"].rstrip("%"))
            memory = human_bytes(stats["MemUsage"].split(" / ", maxsplit=1)[0])
            metrics.append(
                {"time_utc": now.isoformat(), "cpu_percent": cpu, "memory_bytes": memory}
            )
        except (subprocess.CalledProcessError, KeyError, ValueError, json.JSONDecodeError):
            metrics.append({"time_utc": now.isoformat(), "container_sample_error": True})

        for path in latencies:
            status, duration_ms = api_sample(args.base_url + path)
            latencies[path].append(duration_ms)
            if status != 200:
                api_failures[path] += 1

        sample_deadline += args.sample_seconds
        time.sleep(max(0, sample_deadline - time.monotonic()))

    end_utc = datetime.now(UTC)
    final = db_state(args.container)
    state = json.loads(docker("inspect", args.container, "--format", "{{json .State}}"))
    restart_count = int(docker("inspect", args.container, "--format", "{{.RestartCount}}"))
    logs = docker("logs", args.container)
    error_markers = (
        "host collection failed; retry scheduled",
        "metric persistence failed",
        "retention cleanup failed",
    )
    collector_errors = {marker: logs.count(marker) for marker in error_markers}

    timestamps = [datetime.fromisoformat(value).replace(tzinfo=UTC) for value in final["rows"]]
    in_window = [value for value in timestamps if start_utc <= value <= end_utc]
    deltas = [
        (right - left).total_seconds()
        for left, right in zip(in_window, in_window[1:], strict=False)
    ]
    expected = (
        math.floor((in_window[-1] - in_window[0]).total_seconds() / 60) + 1 if in_window else 0
    )
    valid_metrics = [row for row in metrics if "cpu_percent" in row]
    db_growth = (
        int(final["db_bytes"])
        + int(final["wal_bytes"])
        - (int(baseline["db_bytes"]) + int(baseline["wal_bytes"]))
    )
    observed_rows = len(in_window)
    rows_added = len(final["rows"]) - len(baseline["rows"])
    bytes_per_row = max(0, db_growth) / max(1, rows_added)
    daily_growth_estimate = bytes_per_row * 1440
    retained_growth_estimate = daily_growth_estimate * args.retention_days
    baseline_db_wal_bytes = int(baseline["db_bytes"]) + int(baseline["wal_bytes"])

    report = {
        "started_at_utc": start_utc.isoformat(),
        "ended_at_utc": end_utc.isoformat(),
        "elapsed_seconds": round((end_utc - start_utc).total_seconds(), 1),
        "collection_interval_seconds": 5,
        "history_interval_seconds": 60,
        "sample_interval_seconds": args.sample_seconds,
        "samples": len(metrics),
        "cpu_percent_average": round(
            statistics.fmean(row["cpu_percent"] for row in valid_metrics), 3
        )
        if valid_metrics
        else None,
        "cpu_percent_max": round(max(row["cpu_percent"] for row in valid_metrics), 3)
        if valid_metrics
        else None,
        "memory_bytes_average": round(
            statistics.fmean(row["memory_bytes"] for row in valid_metrics)
        )
        if valid_metrics
        else None,
        "memory_bytes_max": max((row["memory_bytes"] for row in valid_metrics), default=None),
        "api": {
            path: {
                "samples": len(values),
                "average_ms": round(statistics.fmean(values), 3) if values else None,
                "p95_ms": round(percentile95(values), 3) if values else None,
                "non_200_or_failed": api_failures[path],
            }
            for path, values in latencies.items()
        },
        "database": {
            "start_db_bytes": baseline["db_bytes"],
            "end_db_bytes": final["db_bytes"],
            "start_wal_bytes": baseline["wal_bytes"],
            "end_wal_bytes": final["wal_bytes"],
            "total_growth_bytes": db_growth,
            "start_metric_rows": len(baseline["rows"]),
            "end_metric_rows": len(final["rows"]),
            "rows_in_window": observed_rows,
            "expected_rows_between_first_and_last_sample": expected,
            "missing_rows_estimate": max(0, expected - observed_rows),
            "duplicate_timestamps_in_database": final["duplicate_timestamps"],
            "max_metric_gap_seconds": max(deltas, default=None),
            "metrics_missing_gap_over_90_seconds": sum(gap > 90 for gap in deltas),
            "measured_bytes_per_insert_estimate": round(bytes_per_row, 1),
            "history_retention_days": args.retention_days,
            "estimated_growth_bytes_per_day_before_retention": round(daily_growth_estimate),
            "estimated_growth_bytes_at_retention_cap": round(retained_growth_estimate),
            "estimated_db_plus_wal_bytes_at_retention_cap": round(
                baseline_db_wal_bytes + retained_growth_estimate
            ),
            "estimated_db_plus_wal_bytes_after_30_days_with_retention": round(
                baseline_db_wal_bytes + daily_growth_estimate * min(30, args.retention_days)
            ),
        },
        "collector_error_counts": collector_errors,
        "container_state": state,
        "container_restart_count": restart_count,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
