"""Run a 15-minute local API/SQLite recovery-policy soak in an isolated temp DB."""

import argparse
import json
import logging
import math
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe

import psutil
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from homepilot.core.auth import hash_password  # noqa: E402
from homepilot.core.config import Settings  # noqa: E402
from homepilot.db.database import sqlite_file_sizes  # noqa: E402
from homepilot.db.models import (  # noqa: E402
    ActionRequest,
    Admin,
    AlertRule,
    Base,
    Host,
    Incident,
    RecoveryPolicy,
    Service,
    ServiceObservation,
)
from homepilot.main import create_app  # noqa: E402
from sqlalchemy import func, select  # noqa: E402


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(fraction * len(ordered)) - 1)], 3)


def run(output: Path, duration_seconds: int = 900) -> dict:
    logging.getLogger("homepilot").setLevel(logging.WARNING)
    logging.disable(logging.CRITICAL)
    output.mkdir(parents=True, exist_ok=True)
    latencies: list[float] = []
    policy_latencies: dict[str, list[float]] = {str(count): [] for count in (10, 50, 100)}
    sample_cpu: list[float] = []
    sample_rss: list[int] = []
    expected_requests = failures = stale_results = duplicate_ids = cycles = 0
    process = psutil.Process()
    process.cpu_percent(None)
    started = datetime.now(UTC)
    started_monotonic = time.monotonic()

    with tempfile.TemporaryDirectory(prefix="homepilot-phase6-soak-") as temporary:
        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=f"sqlite:///{(Path(temporary) / 'phase6-soak.db').as_posix()}",
            collection_mode="MOCK",
            metrics_enabled=False,
            session_cookie_secure=False,
            recovery_executor_mode="DISABLED",
        )
        app = create_app(settings, initialize_schema=True)
        Base.metadata.create_all(app.state.engine)
        now = datetime.now(UTC)
        password = token_urlsafe(30)
        try:
            with app.state.session_factory.begin() as session:
                session.add(Host(id="local"))
                session.add(
                    Admin(username="phase6-soak-admin", password_hash=hash_password(password))
                )
                for index in range(100):
                    service_id = f"phase6-soak-{index + 1:03}"
                    session.add(
                        Service(
                            id=service_id,
                            name=f"Isolated fixture {index + 1:03}",
                            service_type="APPLICATION",
                            adapter_type="HTTP",
                            host_id="local",
                            target_url="http://127.0.0.1:18096/health",
                            check_interval_seconds=3600,
                            enabled=True,
                        )
                    )
                    session.add(
                        AlertRule(
                            id=f"phase6-rule-{index + 1:03}",
                            name=f"Fixture health {index + 1:03}",
                            rule_type="SERVICE_HEALTH",
                            target_type="SERVICE",
                            target_id=service_id,
                            enabled=True,
                            channel_ids=[],
                        )
                    )
                session.flush()
                for index in range(100):
                    service_id = f"phase6-soak-{index + 1:03}"
                    session.add(
                        ServiceObservation(
                            service_id=service_id,
                            observed_at=now,
                            execution_state="RUNNING",
                            health_state="UNHEALTHY",
                            task_state="UNKNOWN",
                            source="FIXTURE",
                            quality="OBSERVED",
                            consecutive_failures=5,
                        )
                    )
                    session.add(
                        Incident(
                            rule_id=f"phase6-rule-{index + 1:03}",
                            rule_name=f"Fixture health {index + 1:03}",
                            target_type="SERVICE",
                            target_id=service_id,
                            target_key=service_id,
                            status="OPEN",
                            severity="CRITICAL",
                            first_seen_at=now - timedelta(minutes=5),
                            last_observed_at=now,
                            cause="isolated synthetic unhealthy observation",
                        )
                    )
                    session.add(
                        RecoveryPolicy(
                            service_id=service_id,
                            enabled=True,
                            allowed_actions=["RESTART"],
                            allowed_incident_types=["SERVICE_HEALTH"],
                            minimum_consecutive_failures=3,
                            minimum_incident_seconds=60,
                            maximum_attempts=2,
                            cooldown_seconds=900,
                            execution_timeout_seconds=60,
                            verification_timeout_seconds=120,
                            hourly_limit=2,
                            daily_limit=3,
                            approval_required=True,
                        )
                    )
        except Exception:
            app.state.engine.dispose()
            raise

        with TestClient(app, raise_server_exceptions=False) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={"username": "phase6-soak-admin", "password": password},
                headers={"Origin": "http://testserver"},
            )
            if login.status_code != 200:
                raise RuntimeError(f"isolated test login failed: {login.status_code}")
            password = ""
            initial_db, initial_wal = sqlite_file_sizes(settings.database_url)
            deadline = started_monotonic + duration_seconds
            while time.monotonic() < deadline:
                cycle_start = time.monotonic()
                for service_count in (5, 10, 30):
                    for index in range(service_count):
                        request_started = time.perf_counter()
                        response = client.post(
                            "/api/v1/recovery/dry-run",
                            json={
                                "service_id": f"phase6-soak-{index + 1:03}",
                                "action": "RESTART",
                            },
                            headers={"Origin": "http://testserver"},
                        )
                        latencies.append((time.perf_counter() - request_started) * 1000)
                        expected_requests += 1
                        if response.status_code != 200:
                            failures += 1
                        else:
                            decision = response.json()
                            if not decision["allowed"] or decision["execution_available"]:
                                failures += 1
                            if decision["service_health"] in {"UNKNOWN", "STALE"}:
                                stale_results += 1
                    cycles += 1
                for policy_count in (10, 50, 100):
                    request_started = time.perf_counter()
                    response = client.get(
                        f"/api/v1/recovery/policies?limit={policy_count}&offset=0"
                    )
                    policy_latencies[str(policy_count)].append(
                        (time.perf_counter() - request_started) * 1000
                    )
                    if response.status_code != 200 or len(response.json()["items"]) != policy_count:
                        failures += 1
                with app.state.session_factory() as session:
                    ids = list(session.scalars(select(ActionRequest.id)))
                    if len(ids) != len(set(ids)):
                        duplicate_ids += 1
                sample_cpu.append(process.cpu_percent(None))
                sample_rss.append(process.memory_info().rss)
                remaining = deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(30, remaining))
                if time.monotonic() <= cycle_start:
                    raise RuntimeError("soak clock did not advance")
            final_db, final_wal = sqlite_file_sizes(settings.database_url)
            with app.state.session_factory() as session:
                rows = session.scalar(select(func.count(ActionRequest.id))) or 0

        elapsed = time.monotonic() - started_monotonic
        result = {
            "started_at_utc": started.isoformat(),
            "actual_duration_seconds": round(elapsed, 2),
            "service_scales": [5, 10, 30],
            "policy_scales": [10, 50, 100],
            "cycles": cycles,
            "dry_run_requests_expected": expected_requests,
            "dry_run_rows_stored": rows,
            "request_failures": failures,
            "duplicate_ids_detected": duplicate_ids,
            "unexpected_unknown_or_stale_decisions": stale_results,
            "api_ms": {
                "average": round(statistics.mean(latencies), 3) if latencies else None,
                "p95": percentile(latencies, 0.95),
                "p99": percentile(latencies, 0.99),
                "maximum": round(max(latencies), 3) if latencies else None,
            },
            "policy_list_ms": {
                count: {
                    "average": round(statistics.mean(values), 3),
                    "p95": percentile(values, 0.95),
                }
                for count, values in policy_latencies.items()
                if values
            },
            "process_cpu_percent": {
                "average": round(statistics.mean(sample_cpu), 3) if sample_cpu else None,
                "maximum": round(max(sample_cpu), 3) if sample_cpu else None,
                "measurement": (
                    "Windows Python test process sampled once per cycle; "
                    "not HomePilot container CPU"
                ),
            },
            "process_rss_bytes": {
                "average": round(statistics.mean(sample_rss)) if sample_rss else None,
                "maximum": max(sample_rss) if sample_rss else None,
                "measurement": "Windows Python test process RSS; not container memory",
            },
            "sqlite_bytes": {
                "initial_db": initial_db,
                "initial_wal": initial_wal,
                "final_db": final_db,
                "final_wal": final_wal,
                "db_delta": final_db - initial_db,
                "wal_delta": final_wal - initial_wal,
            },
            "executor_enabled": False,
            "external_notifications": False,
        }
        artifact = output / "phase6-soak.json"
        artifact.write_text(
            json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (output / "phase6-soak.md").write_text(
            "# Phase 6 격리 안정성 측정\n\n"
            f"- 실제 시간: {result['actual_duration_seconds']}초\n"
            f"- 서비스 규모: 5/10/30, 정책 조회: 10/50/100\n"
            f"- Dry Run 요청: 예상 {expected_requests}, DB {rows}, 실패 {failures}\n"
            f"- API 평균/p95/p99/최대(ms): {result['api_ms']}\n"
            f"- DB/WAL delta(bytes): {result['sqlite_bytes']['db_delta']} / "
            f"{result['sqlite_bytes']['wal_delta']}\n"
            "- 실행기는 비활성 상태이며, 모든 요청은 실제 대상 변경 없는 Dry Run입니다.\n",
            encoding="utf-8",
        )
        app.state.engine.dispose()
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration-seconds", type=int, default=900)
    args = parser.parse_args()
    if args.duration_seconds < 1 or args.duration_seconds > 900:
        parser.error("duration must be between 1 and 900 seconds")
    print(
        json.dumps(
            run(Path("artifacts/verification/phase6"), args.duration_seconds),
            ensure_ascii=False,
            indent=2,
        )
    )
