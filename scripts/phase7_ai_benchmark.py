"""Synthetic Phase 7-B queue/provider benchmark; never uses production data."""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psutil
from fastapi.testclient import TestClient
from sqlalchemy import select

ROOT = Path(__file__).resolve().parents[1]

OUT = ROOT / "artifacts/verification/phase7/ai"


def percentile(values: list[float], q: float) -> float:
    return sorted(values)[round((len(values) - 1) * q)]


def benchmark_scale(service_count: int, now: datetime) -> dict:
    sys.path.insert(0, str(ROOT / "backend"))
    from homepilot.core.auth import hash_password
    from homepilot.core.config import Settings
    from homepilot.db.database import make_engine, make_session_factory, sqlite_file_sizes
    from homepilot.db.models import Admin, AnomalyEvent, Base, TrendEstimate
    from homepilot.main import create_app
    from homepilot.services.ai_analysis import (
        MockProvider,
        RuleProvider,
        build_analysis_input,
        process_one,
        request_job,
    )

    with tempfile.TemporaryDirectory(prefix="homepilot-phase7b-") as temporary:
        database = Path(temporary) / "ai.db"
        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=f"sqlite:///{database}",
            ai_provider="RULE",
            metrics_enabled=False,
            analysis_enabled=False,
        )
        engine = make_engine(settings)
        Base.metadata.create_all(engine)
        factory = make_session_factory(engine)
        period_start = now - timedelta(days=30)
        with factory.begin() as session:
            for index in range(service_count):
                target = f"synthetic-{index:03d}"
                session.add(
                    AnomalyEvent(
                        id=f"anomaly-{index:03d}",
                        dedupe_key=f"dedupe-{index:03d}",
                        target_type="SERVICE",
                        target_id=target,
                        target_name=f"Synthetic {index}",
                        metric="response_ms",
                        source="SYNTHETIC_FIXTURE",
                        scope="test",
                        state="OPEN",
                        severity="WARNING",
                        algorithm="MAD",
                        algorithm_version="stat-v1",
                        baseline_hours=24,
                        first_seen_at=now - timedelta(minutes=5),
                        last_seen_at=now,
                        value=100.0 + index,
                        baseline=80.0,
                        scale=2.0,
                        deviation_score=10.0,
                        sample_count=48,
                        window_start=now - timedelta(hours=1),
                        window_end=now,
                        quality="GOOD",
                        related_observation_id=None,
                        incident_id=None,
                    )
                )
                session.add(
                    TrendEstimate(
                        target_type="SERVICE",
                        target_id=target,
                        target_name=f"Synthetic {index}",
                        metric="response_ms",
                        source="SYNTHETIC_FIXTURE",
                        scope="test",
                        algorithm_version="stat-v1",
                        computed_at=now,
                        window_start=period_start,
                        window_end=now,
                        sample_count=720,
                        current_value=100.0 + index,
                        slope_per_hour=0.02,
                        threshold_value=None,
                        hours_to_threshold=None,
                        status="STABLE",
                        quality="OBSERVED",
                    )
                )

        build_times, rule_times, mock_times, queue_times = [], [], [], []
        benchmark_process = psutil.Process()
        cpu_before = benchmark_process.cpu_times()
        benchmark_started = time.perf_counter()
        payload = None
        evidence = set()
        for _ in range(30):
            started = time.perf_counter()
            with factory() as session:
                payload, evidence = build_analysis_input(
                    session,
                    "ANOMALY_ANALYSIS",
                    period_start,
                    now,
                    max_bytes=settings.ai_max_input_bytes,
                )
            build_times.append((time.perf_counter() - started) * 1000)
            started = time.perf_counter()
            RuleProvider().analyze(payload, evidence)
            rule_times.append((time.perf_counter() - started) * 1000)
            started = time.perf_counter()
            MockProvider().analyze(payload, evidence)
            mock_times.append((time.perf_counter() - started) * 1000)

        job, _ = request_job(factory, settings, "DAILY_REPORT", "system", period_start, now, "RULE")
        duplicate_job, duplicate_again = request_job(
            factory, settings, "DAILY_REPORT", "system", period_start, now, "RULE"
        )
        started = time.perf_counter()
        processed = process_one(factory, settings)
        queue_times.append((time.perf_counter() - started) * 1000)
        with factory() as session:
            row = session.get(type(job), job.id)
            job_status = row.status
            db_jobs = session.scalars(select(type(job))).all()
        db_bytes, wal_bytes = sqlite_file_sizes(settings.database_url)
        process = benchmark_process

        with factory.begin() as session:
            session.add(
                Admin(
                    username="benchmark",
                    password_hash=hash_password("in-memory-only-benchmark-password"),
                )
            )
        app = create_app(settings, initialize_schema=False)
        api_times = []
        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={"username": "benchmark", "password": "in-memory-only-benchmark-password"},
                headers={"Origin": "http://testserver"},
            )
            if login.status_code != 200:
                raise RuntimeError("isolated benchmark login failed")
            for _ in range(30):
                started = time.perf_counter()
                response = client.get("/api/v1/ai/jobs?limit=10")
                api_times.append((time.perf_counter() - started) * 1000)
                if response.status_code != 200:
                    raise RuntimeError("isolated AI job API failed")

        cpu_after = process.cpu_times()
        benchmark_elapsed = max(time.perf_counter() - benchmark_started, 0.001)

        engine.dispose()
        return {
            "services": service_count,
            "synthetic_anomaly_and_trend_rows": service_count,
            "input_bytes": len(json.dumps(payload, separators=(",", ":")).encode()),
            "input_build_ms_avg": round(statistics.mean(build_times), 3),
            "input_build_ms_p95": round(percentile(build_times, 0.95), 3),
            "rule_provider_ms_avg": round(statistics.mean(rule_times), 3),
            "mock_provider_ms_avg": round(statistics.mean(mock_times), 3),
            "queue_process_ms": round(queue_times[0], 3),
            "queue_status": job_status,
            "queue_processed": processed,
            "duplicate_requests_suppressed": int(duplicate_again and job.id == duplicate_job.id),
            "api_jobs_ms_avg": round(statistics.mean(api_times), 3),
            "api_jobs_ms_p95": round(percentile(api_times, 0.95), 3),
            "api_jobs_ms_max": round(max(api_times), 3),
            "cpu_percent_process_avg": round(
                ((cpu_after.user + cpu_after.system) - (cpu_before.user + cpu_before.system))
                / benchmark_elapsed
                * 100,
                2,
            ),
            "rss_bytes_process_snapshot": process.memory_info().rss,
            "db_bytes": db_bytes,
            "wal_bytes": wal_bytes,
            "stored_jobs": len(db_jobs),
            "unexpected_errors": 0,
            "external_ai_calls": 0,
        }


def main() -> None:
    now = datetime.now(UTC)
    results = {
        "mode": "SYNTHETIC_ISOLATED_SQLITE",
        "measured_at_utc": now.isoformat(),
        "environment": "Windows development process; CPU/RSS cover benchmark process",
        "provider_scope": "Rule and Mock in process; Codex CLI not invoked",
        "results": [benchmark_scale(count, now) for count in (5, 10, 30)],
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "benchmark.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    lines = [
        "# Phase 7-B synthetic AI queue benchmark",
        "",
        f"Measured UTC: {results['measured_at_utc']}",
        "Synthetic rows in isolated temporary SQLite. No production data or external AI call.",
        "CPU/RSS are process snapshots, not HomePilot-only resource attribution.",
        "",
        "| Services | Input bytes | Build avg/p95 ms | Rule avg ms | Mock avg ms | Queue ms | "
        "API avg/p95/max ms | DB/WAL bytes | Duplicate jobs | Errors |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for row in results["results"]:
        build = f"{row['input_build_ms_avg']}/{row['input_build_ms_p95']}"
        api = f"{row['api_jobs_ms_avg']}/{row['api_jobs_ms_p95']}/{row['api_jobs_ms_max']}"
        lines.append(
            f"| {row['services']} | {row['input_bytes']} | {build} "
            f"| {row['rule_provider_ms_avg']} | {row['mock_provider_ms_avg']} "
            f"| {row['queue_process_ms']} | {api} | {row['db_bytes']}/{row['wal_bytes']} "
            f"| {row['duplicate_requests_suppressed']} | {row['unexpected_errors']} |"
        )
    (OUT / "benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
