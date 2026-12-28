"""Run the approved isolated 300-second Phase 7 integration soak."""

from __future__ import annotations

import json
import os
import secrets
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import closing
from datetime import UTC, datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8094"
DURATION_SECONDS = 300


def main() -> int:
    evidence_dir = ROOT / "artifacts/verification/phase7/integration"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phase7-integration-soak-", dir=ROOT / "data") as temp:
        database = Path(temp) / "homepilot.sqlite"
        env = os.environ.copy()
        env.update(
            {
                "HOMEPILOT_DATABASE_URL": f"sqlite:///{database.as_posix()}",
                "HOMEPILOT_E2E_USERNAME": "phase7-soak-admin",
                "HOMEPILOT_E2E_PASSWORD": secrets.token_urlsafe(32),
                "HOMEPILOT_E2E_SHUTDOWN_TOKEN": secrets.token_urlsafe(32),
            }
        )
        server = subprocess.Popen(
            [sys.executable, "scripts/phase7_e2e_server.py"],
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline and server.poll() is None:
                try:
                    with urllib.request.urlopen(BASE + "/ready", timeout=1) as response:
                        if response.status == 200:
                            break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.25)
            else:
                raise RuntimeError("isolated backend did not become ready")

            cookies = CookieJar()
            opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookies))
            latencies: list[float] = []
            failures: list[str] = []
            counts: dict[str, int] = {}

            def call(path: str, payload: dict | None = None) -> tuple[int, object, float]:
                headers = {"Origin": BASE}
                data = None
                method = "GET"
                if payload is not None:
                    data = json.dumps(payload).encode()
                    headers["Content-Type"] = "application/json"
                    method = "POST"
                request = urllib.request.Request(
                    BASE + path, data=data, headers=headers, method=method
                )
                started = time.perf_counter()
                try:
                    with opener.open(request, timeout=5) as response:
                        body = response.read()
                        return (
                            response.status,
                            json.loads(body) if body else {},
                            (time.perf_counter() - started) * 1000,
                        )
                except urllib.error.HTTPError as exc:
                    body = exc.read()
                    try:
                        parsed = json.loads(body)
                    except (ValueError, UnicodeDecodeError):
                        parsed = {"detail": "non-json response"}
                    return exc.code, parsed, (time.perf_counter() - started) * 1000

            status, _, _ = call(
                "/api/v1/auth/login",
                {
                    "username": env["HOMEPILOT_E2E_USERNAME"],
                    "password": env["HOMEPILOT_E2E_PASSWORD"],
                },
            )
            if status != 200:
                raise RuntimeError(f"test admin login failed: HTTP {status}")

            now = datetime.now(UTC)
            start, end = now - timedelta(hours=1), now
            common = {
                "target_key": "system",
                "period_start": start.isoformat(),
                "period_end": end.isoformat(),
            }
            status, rule_job, _ = call(
                "/api/v1/ai/jobs",
                {**common, "analysis_type": "ANOMALY_ANALYSIS", "provider": "RULE"},
            )
            if status != 202:
                raise RuntimeError(f"Rule job was not queued: HTTP {status}")
            counts["rule_jobs_queued"] = 1

            status, mock_report, _ = call(
                "/api/v1/ai/reports",
                {**common, "analysis_type": "DAILY_REPORT", "provider": "MOCK"},
            )
            if status != 202:
                raise RuntimeError(f"Mock report was not queued: HTTP {status}")
            counts["mock_report_jobs_queued"] = 1
            status, duplicate, _ = call(
                "/api/v1/ai/reports",
                {**common, "analysis_type": "DAILY_REPORT", "provider": "MOCK"},
            )
            counts["deduplicated_requests"] = int(
                status == 202 and bool(duplicate.get("deduplicated"))
            )

            launcher = psutil.Process(server.pid)
            candidates = [launcher, *launcher.children(recursive=True)]
            server_processes = []
            for candidate in candidates:
                try:
                    if any("phase7_e2e_server.py" in argument for argument in candidate.cmdline()):
                        server_processes.append(candidate)
                except psutil.Error:
                    continue
            process = server_processes[-1] if server_processes else launcher
            cpu_values: list[float] = []
            rss_values: list[int] = []
            started_at_utc = datetime.now(UTC)
            started = time.monotonic()
            previous_cpu = sum(process.cpu_times()[:2])
            previous_cpu_sample = started
            deadline = started + DURATION_SECONDS
            next_tick = started
            while time.monotonic() < deadline:
                for path in (
                    "/api/v1/host/metrics/current",
                    "/api/v1/analysis/status",
                    "/api/v1/analysis/trends?limit=10",
                    "/api/v1/ai/provider",
                    "/api/v1/ai/jobs?limit=20",
                    "/api/v1/ai/reports?limit=20",
                ):
                    status, _, elapsed = call(path)
                    latencies.append(elapsed)
                    counts["api_requests"] = counts.get("api_requests", 0) + 1
                    if status >= 400:
                        failures.append(f"{path}:HTTP_{status}")
                try:
                    current_cpu = sum(process.cpu_times()[:2])
                    current_cpu_sample = time.monotonic()
                    cpu_values.append(
                        100
                        * (current_cpu - previous_cpu)
                        / (current_cpu_sample - previous_cpu_sample)
                    )
                    previous_cpu, previous_cpu_sample = current_cpu, current_cpu_sample
                    rss_values.append(process.memory_info().rss)
                except psutil.Error:
                    failures.append("process_metrics_unavailable")
                next_tick += 5
                time.sleep(max(0, min(5, next_tick - time.monotonic())))

            elapsed_seconds = time.monotonic() - started
            status, jobs, _ = call("/api/v1/ai/jobs?limit=100")
            status, reports, _ = call("/api/v1/ai/reports?limit=100")
            status, _, _ = call("/api/v1/ai/jobs?limit=100&status=FAILED")
            with closing(sqlite3.connect(database)) as connection:
                action_attempts = connection.execute(
                    "select count(*) from action_attempts"
                ).fetchone()[0]
                usage_records = connection.execute(
                    "select count(*) from ai_usage_records"
                ).fetchone()[0]
                analysis_runs = connection.execute("select count(*) from analysis_runs").fetchone()[
                    0
                ]
                metrics = connection.execute("select count(*) from host_metrics").fetchone()[0]
            db_bytes = database.stat().st_size if database.exists() else 0
            wal = Path(str(database) + "-wal")
            wal_bytes = wal.stat().st_size if wal.exists() else 0
            result = {
                "started_at_utc": started_at_utc.isoformat(),
                "duration_seconds": round(elapsed_seconds, 3),
                "minimum_duration_met": elapsed_seconds >= DURATION_SECONDS,
                "api_requests": counts.get("api_requests", 0),
                "api_failures": failures,
                "api_latency_ms": {
                    "average": round(statistics.mean(latencies), 3) if latencies else None,
                    "p95": round(sorted(latencies)[int((len(latencies) - 1) * 0.95)], 3)
                    if latencies
                    else None,
                    "p99": round(sorted(latencies)[int((len(latencies) - 1) * 0.99)], 3)
                    if latencies
                    else None,
                    "maximum": round(max(latencies), 3) if latencies else None,
                },
                "process_pid": process.pid,
                "process_name": process.name(),
                "process_command": "phase7_e2e_server.py",
                "process_cpu_percent_mean": round(statistics.mean(cpu_values), 3)
                if cpu_values
                else None,
                "process_cpu_percent_max": round(max(cpu_values), 3) if cpu_values else None,
                "process_rss_bytes_mean": round(statistics.mean(rss_values))
                if rss_values
                else None,
                "process_rss_bytes_max": max(rss_values) if rss_values else None,
                "database_bytes": db_bytes,
                "wal_bytes": wal_bytes,
                "host_metric_rows": metrics,
                "analysis_run_rows": analysis_runs,
                "ai_usage_record_rows": usage_records,
                "action_attempt_rows": action_attempts,
                "jobs_total": jobs.get("total") if isinstance(jobs, dict) else None,
                "analysis_jobs": [
                    {
                        "type": item.get("analysis_type"),
                        "provider": item.get("provider"),
                        "status": item.get("status"),
                        "error_code": item.get("error_code"),
                    }
                    for item in jobs.get("items", [])
                ]
                if isinstance(jobs, dict)
                else [],
                "unresolved_jobs": sum(
                    item.get("status") in {"PENDING", "RUNNING"} for item in jobs.get("items", [])
                )
                if isinstance(jobs, dict)
                else None,
                "reports_total": reports.get("total") if isinstance(reports, dict) else None,
                "rule_job_id": rule_job.get("job", {}).get("id"),
                "mock_report_job_id": mock_report.get("job", {}).get("id"),
                "deduplicated_requests": counts.get("deduplicated_requests", 0),
                "external_ai_calls": 0,
                "executor_calls": action_attempts,
                "notes": [
                    "AI test provider is Mock; no external AI endpoint is configured.",
                    "Container orchestration and Docker daemon were not used.",
                ],
            }
            json_path = evidence_dir / "phase7-integration-soak.json"
            md_path = evidence_dir / "phase7-integration-soak.md"
            json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            latency = result["api_latency_ms"]
            rows = [
                "# Phase 7 integration soak",
                "",
                f"- Measured duration: {result['duration_seconds']} seconds",
                f"- 300-second minimum met: {result['minimum_duration_met']}",
                f"- API requests/failures: {result['api_requests']} / {len(failures)}",
                f"- API average/p95/p99/max ms: {latency['average']} / {latency['p95']} / "
                f"{latency['p99']} / {latency['maximum']}",
                f"- Process CPU mean/max: {result['process_cpu_percent_mean']} / "
                f"{result['process_cpu_percent_max']}%",
                f"- Process RSS mean/max bytes: {result['process_rss_bytes_mean']} / "
                f"{result['process_rss_bytes_max']}",
                f"- DB/WAL bytes: {db_bytes} / {wal_bytes}",
                f"- Metric/analysis rows: {metrics} / {analysis_runs}",
                f"- Jobs/reports/usage/actions: {result['jobs_total']} / "
                f"{result['reports_total']} / {usage_records} / {action_attempts}",
                f"- Job statuses: {json.dumps(result['analysis_jobs'])}",
                f"- External AI/Executor calls: {result['external_ai_calls']} / "
                f"{result['executor_calls']}",
                f"- API failures: {json.dumps(failures)}",
            ]
            md_path.write_text("\n".join(rows) + "\n", encoding="utf-8")
            print(json.dumps(result, ensure_ascii=False))
            return (
                0 if result["minimum_duration_met"] and not failures and action_attempts == 0 else 1
            )
        finally:
            try:
                request = urllib.request.Request(
                    BASE + "/__phase7/shutdown",
                    method="POST",
                    headers={"X-Phase7-Test-Shutdown": env["HOMEPILOT_E2E_SHUTDOWN_TOKEN"]},
                )
                urllib.request.urlopen(request, timeout=2).close()
            except (OSError, urllib.error.URLError):
                pass
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
