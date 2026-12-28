"""Synthetic, isolated Phase 7-A scale and API latency check."""

from __future__ import annotations

import json
import platform
import statistics
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psutil
from fastapi.testclient import TestClient
from sqlalchemy import func, select

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "artifacts" / "verification" / "phase7" / "statistics"


def percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[round((len(ordered) - 1) * quantile)]


def run_scale(service_count: int, now: datetime) -> dict:
    sys.path.insert(0, str(ROOT / "backend"))
    from homepilot.core.auth import hash_password
    from homepilot.core.config import Settings
    from homepilot.db.database import make_engine, make_session_factory, sqlite_file_sizes
    from homepilot.db.models import (
        Admin,
        AnomalyEvent,
        Base,
        Service,
        ServiceObservation,
        TrendEstimate,
    )
    from homepilot.main import create_app
    from homepilot.services.analysis import run_analysis

    with tempfile.TemporaryDirectory(prefix="homepilot-phase7-") as temporary:
        database = Path(temporary) / "synthetic.db"
        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=f"sqlite:///{database}",
            analysis_enabled=False,
            collection_mode="MOCK",
        )
        engine = make_engine(settings)
        Base.metadata.create_all(engine)
        factory = make_session_factory(engine)
        expected = service_count * 30 * 24
        with factory.begin() as session:
            for service_index in range(service_count):
                service_id = f"synthetic-{service_index:02d}"
                session.add(
                    Service(
                        id=service_id,
                        name=f"Synthetic Service {service_index:02d}",
                        service_type="APPLICATION",
                        adapter_type="HTTP",
                        check_interval_seconds=3600,
                        timeout_seconds=3,
                        failure_threshold=3,
                        recovery_threshold=2,
                        target_url="http://127.0.0.1:1/health",
                        enabled=True,
                    )
                )
                for sample_index in range(30 * 24):
                    observed_at = now - timedelta(hours=30 * 24 - sample_index)
                    session.add(
                        ServiceObservation(
                            service_id=service_id,
                            observed_at=observed_at,
                            source="SYNTHETIC_FIXTURE",
                            quality="OBSERVED",
                            health_state="HEALTHY",
                            execution_state="SUCCESS",
                            task_state="UNKNOWN",
                            target_snapshot="0" * 64,
                            response_ms=80 + service_index + sample_index * 0.002,
                        )
                    )
        process = psutil.Process()
        cpu_samples: list[float] = []
        rss_samples: list[int] = []
        stop_sampling = threading.Event()

        def sample_resources() -> None:
            while not stop_sampling.wait(0.1):
                try:
                    cpu_samples.append(process.cpu_percent(interval=None))
                    rss_samples.append(process.memory_info().rss)
                except psutil.Error:
                    break

        process.cpu_percent(interval=None)
        sampler = threading.Thread(target=sample_resources, daemon=True)
        sampler.start()
        cpu_before = process.cpu_times()
        started = time.perf_counter()
        runs = []
        run_durations = []
        for hours in (24, 24 * 7, 24 * 30):
            window_started = time.perf_counter()
            runs.append(
                run_analysis(
                    factory, now=now, min_samples=30, short_baseline_hours=1, baseline_hours=hours
                )
            )
            run_durations.append(time.perf_counter() - window_started)
        elapsed = time.perf_counter() - started
        cpu_after = process.cpu_times()
        with factory() as session:
            total_rows = session.scalar(select(func.count()).select_from(ServiceObservation)) or 0
            trend_rows = session.scalar(select(func.count()).select_from(TrendEstimate)) or 0
            anomaly_rows = session.scalars(select(AnomalyEvent)).all()
            unique_dedupe = len({row.dedupe_key for row in anomaly_rows})
        db_size, wal_size = sqlite_file_sizes(settings.database_url)
        rss = process.memory_info().rss

        with factory.begin() as session:
            session.query(Service).update({Service.enabled: False})
            session.add(
                Admin(
                    username="synthetic-admin",
                    password_hash=hash_password("in-memory-only-test-password"),
                )
            )
        app = create_app(settings, initialize_schema=False)
        api_times: list[float] = []
        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={"username": "synthetic-admin", "password": "in-memory-only-test-password"},
                headers={"Origin": "http://testserver"},
            )
            if login.status_code != 200:
                raise RuntimeError(f"isolated API login failed with {login.status_code}")
            for _ in range(30):
                request_started = time.perf_counter()
                response = client.get("/api/v1/analysis/trends?limit=100")
                api_times.append((time.perf_counter() - request_started) * 1000)
                if response.status_code != 200:
                    raise RuntimeError(f"isolated analysis API failed with {response.status_code}")
        stop_sampling.set()
        sampler.join(timeout=1)
        engine.dispose()
        return {
            "services": service_count,
            "synthetic_period_days": 30,
            "expected_observations": expected,
            "actual_observations": total_rows,
            "analysis_windows_hours": [24, 168, 720],
            "run_seconds_total": round(elapsed, 3),
            "run_seconds_per_window": [round(value, 3) for value in run_durations],
            "process_cpu_seconds": round(
                (cpu_after.user + cpu_after.system) - (cpu_before.user + cpu_before.system), 3
            ),
            "process_cpu_percent_avg": round(statistics.mean(cpu_samples), 2) if cpu_samples else 0,
            "process_cpu_percent_max": round(max(cpu_samples), 2) if cpu_samples else 0,
            "process_rss_bytes_avg": round(statistics.mean(rss_samples)) if rss_samples else rss,
            "process_rss_bytes_max": max(rss_samples, default=rss),
            "db_bytes_after": db_size,
            "wal_bytes_after": wal_size,
            "trend_rows": trend_rows,
            "anomaly_rows": len(anomaly_rows),
            "duplicate_anomaly_keys": len(anomaly_rows) - unique_dedupe,
            "errors": 0,
            "api_trend_get_ms_avg": round(statistics.mean(api_times), 3),
            "api_trend_get_ms_p95": round(percentile(api_times, 0.95) or 0, 3),
            "api_trend_get_ms_max": round(max(api_times), 3),
            "analysis_runs": [
                {**run, "completed_at": run["completed_at"].isoformat()} for run in runs
            ],
        }


def main() -> None:
    now = datetime.now(UTC)
    results = {
        "mode": "SYNTHETIC_ONLY",
        "measured_at_utc": now.isoformat(),
        "os": platform.platform(),
        "cpu_count": psutil.cpu_count(logical=True),
        "results": [run_scale(count, now) for count in (5, 10, 30)],
    }
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "benchmark.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    rows = [
        "# Phase 7-A synthetic benchmark",
        "",
        f"Measured (UTC): {results['measured_at_utc']}",
        f"Environment: {results['os']} · logical CPUs {results['cpu_count']}",
        "",
        "| Svc | Rows | Analyze s | API avg/p95/max ms | DB/WAL B | RSS avg/max B | Dups |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for result in results["results"]:
        values = (
            result["services"],
            result["actual_observations"],
            result["run_seconds_total"],
            result["api_trend_get_ms_avg"],
            result["api_trend_get_ms_p95"],
            result["api_trend_get_ms_max"],
            result["db_bytes_after"],
            result["wal_bytes_after"],
            f"{result['process_rss_bytes_avg']}/{result['process_rss_bytes_max']}",
            result["anomaly_rows"],
            result["duplicate_anomaly_keys"],
        )
        rows.append("| {} | {} | {} | {} / {} / {} | {} / {} | {} | {} / {} |".format(*values))
    rows += [
        "",
        "All rows are generated fixtures in temporary SQLite databases.",
        "No production or Docker daemon data was used.",
    ]
    (OUTPUT / "benchmark.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
