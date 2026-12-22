"""Run a local-only alerting soak with synthetic HomePilot data and no external channels."""

import argparse
import json
import logging
import math
import statistics
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import psutil
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from homepilot.core.auth import hash_password
from homepilot.core.config import Settings
from homepilot.db.database import sqlite_file_sizes
from homepilot.db.models import (
    Admin,
    AlertRule,
    Host,
    HostMetric,
    Incident,
    Notification,
    NotificationDelivery,
    Service,
    ServiceObservation,
)
from homepilot.main import create_app
from sqlalchemy import func, select


def percentile(values: list[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil(fraction * len(ordered)) - 1)
    return round(ordered[index], 3)


def run(duration_seconds: int, output: Path) -> dict:
    output.mkdir(parents=True, exist_ok=True)
    api_latencies: list[float] = []
    eval_latencies: list[float] = []
    cpu_samples: list[float] = []
    ram_samples: list[int] = []
    api_requests = 0
    api_failures = 0
    api_status_counts: dict[str, int] = {}
    scenario_samples = {
        "services_5_rules_10": 0,
        "services_10_rules_50": 0,
        "services_30_rules_100": 0,
    }
    process = psutil.Process()
    process.cpu_percent(None)
    start_utc = datetime.now(UTC)

    with tempfile.TemporaryDirectory(prefix="homepilot-phase5-") as directory:
        database_url = f"sqlite:///{Path(directory, 'phase5-soak.db').as_posix()}"
        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=database_url,
            collection_mode="MOCK",
            metrics_enabled=False,
            collection_interval_seconds=5,
            external_notifications_enabled=False,
            session_cookie_secure=False,
        )
        logging.getLogger("homepilot").setLevel(logging.WARNING)
        logging.getLogger("httpx2").setLevel(logging.WARNING)
        app = create_app(settings, initialize_schema=True)
        with TestClient(app, raise_server_exceptions=False) as client:
            password = uuid4().hex + uuid4().hex
            with app.state.session_factory.begin() as session:
                session.add(Host(id="local"))
                session.add(
                    Admin(username="phase5-soak-admin", password_hash=hash_password(password))
                )
                rules = list(session.scalars(select(AlertRule)))
                for rule in rules:
                    rule.enabled = False
                services = []
                for index in range(30):
                    service = Service(
                        id=f"phase5-svc-{index + 1:02}",
                        name=f"Synthetic service {index + 1:02}",
                        service_type="APPLICATION",
                        host_id="local",
                        adapter_type="MOCK",
                        check_interval_seconds=3600,
                        failure_threshold=3,
                        recovery_threshold=2,
                        enabled=True,
                        registered_at=start_utc,
                        modified_at=start_utc,
                        last_observed_at=start_utc,
                    )
                    services.append(service)
                    session.add(service)
                for index in range(100):
                    session.add(
                        AlertRule(
                            id=f"phase5-rule-{index + 1:03}",
                            name=f"Synthetic rule {index + 1:03}",
                            rule_type="CPU" if index < 10 else "SERVICE_HEALTH",
                            target_type="HOST" if index < 10 else "SERVICE",
                            target_id=None if index < 10 else services[(index - 10) % 30].id,
                            enabled=index < 10,
                            warning_threshold=70,
                            critical_threshold=90,
                            duration_seconds=0,
                            critical_duration_seconds=0,
                            consecutive_failures=1,
                            recovery_successes=2,
                            cooldown_seconds=300,
                            channel_ids=[],
                        )
                    )
            login = client.post(
                "/api/v1/auth/login",
                json={"username": "phase5-soak-admin", "password": password},
                headers={"Origin": "http://testserver"},
            )
            password = ""  # The temporary credential is not retained after login.
            if login.status_code != 200:
                raise RuntimeError(f"isolated API login failed ({login.status_code})")
            db_before, wal_before = sqlite_file_sizes(database_url)
            process_start = time.monotonic()
            next_sample = process_start
            next_api = process_start
            next_resource_sample = process_start
            while time.monotonic() - process_start < duration_seconds:
                elapsed = time.monotonic() - process_start
                stage = min(2, int(elapsed // (duration_seconds / 3)))
                service_count, rule_count = ((5, 10), (10, 50), (30, 100))[stage]
                stage_key = (
                    "services_5_rules_10",
                    "services_10_rules_50",
                    "services_30_rules_100",
                )[stage]
                now_utc = datetime.now(UTC)
                if time.monotonic() >= next_sample:
                    failing_stage = stage == 1
                    with app.state.session_factory.begin() as session:
                        active_rules = list(session.scalars(select(AlertRule)))
                        for rule in active_rules:
                            rule.enabled = (
                                rule.id.startswith("phase5-rule-")
                                and int(rule.id.removeprefix("phase5-rule-")) <= rule_count
                            )
                        session.add(
                            HostMetric(
                                host_id="local",
                                measured_at=now_utc,
                                collection_mode="MOCK",
                                host_scope="synthetic-fixture",
                                collection_status="SUCCESS",
                                quality="MOCK",
                                cpu_percent=96.0 if failing_stage else 42.0,
                                memory_percent=88.0 if failing_stage else 55.0,
                                disk_percent=60.0,
                            )
                        )
                        for index, service in enumerate(services[:service_count]):
                            failed = failing_stage and index < max(1, service_count // 3)
                            session.add(
                                ServiceObservation(
                                    service_id=service.id,
                                    observed_at=now_utc,
                                    execution_state="RUNNING",
                                    health_state="UNHEALTHY" if failed else "HEALTHY",
                                    task_state="UNKNOWN",
                                    source="MOCK",
                                    quality="OBSERVED",
                                    response_ms=45.0 if failed else 12.0,
                                    consecutive_successes=0 if failed else 2,
                                    consecutive_failures=3 if failed else 0,
                                )
                            )
                    started = time.perf_counter()
                    from homepilot.services.alerting import evaluate_rules

                    evaluate_rules(app.state.session_factory, settings, now_utc)
                    eval_latencies.append((time.perf_counter() - started) * 1000)
                    scenario_samples[stage_key] += 1
                    next_sample += 5
                if time.monotonic() >= next_api:
                    for path in (
                        "/api/v1/incidents?limit=20",
                        "/api/v1/notifications?limit=20",
                    ):
                        started = time.perf_counter()
                        response = client.get(path)
                        api_latencies.append((time.perf_counter() - started) * 1000)
                        api_requests += 1
                        key = str(response.status_code)
                        api_status_counts[key] = api_status_counts.get(key, 0) + 1
                        if response.status_code != 200:
                            api_failures += 1
                    next_api += 1
                if time.monotonic() >= next_resource_sample:
                    cpu_samples.append(process.cpu_percent(None))
                    ram_samples.append(process.memory_info().rss)
                    next_resource_sample += 5
                time.sleep(0.02)
            duration_actual = time.monotonic() - process_start
            with app.state.session_factory() as session:
                db_after, wal_after = sqlite_file_sizes(database_url)
                incidents = session.scalar(select(func.count()).select_from(Incident)) or 0
                notifications = session.scalar(select(func.count()).select_from(Notification)) or 0
                deliveries = (
                    session.scalar(select(func.count()).select_from(NotificationDelivery)) or 0
                )
                service_rows = (
                    session.scalar(select(func.count()).select_from(ServiceObservation)) or 0
                )
                host_rows = session.scalar(select(func.count()).select_from(HostMetric)) or 0
                active_duplicate_groups = session.execute(
                    select(Incident.rule_id, Incident.target_key, func.count())
                    .where(Incident.status != "RESOLVED")
                    .group_by(Incident.rule_id, Incident.target_key)
                    .having(func.count() > 1)
                ).all()
                outbox_pending = (
                    session.scalar(
                        select(func.count())
                        .select_from(NotificationDelivery)
                        .where(NotificationDelivery.status.in_(["PENDING", "SENDING"]))
                    )
                    or 0
                )
        end_utc = datetime.now(UTC)
        result = {
            "mode": "synthetic-local-api-and-sqlite",
            "external_notifications_enabled": False,
            "started_at_utc": start_utc.isoformat(),
            "ended_at_utc": end_utc.isoformat(),
            "duration_seconds": round(duration_actual, 2),
            "requested_duration_seconds": duration_seconds,
            "scenario_samples": scenario_samples,
            "services_configured_max": 30,
            "rules_configured_max": 100,
            "api_requests": api_requests,
            "api_failures": api_failures,
            "api_status_counts": api_status_counts,
            "api_ms": {
                "average": round(statistics.fmean(api_latencies), 3) if api_latencies else None,
                "p95": percentile(api_latencies, 0.95),
                "p99": percentile(api_latencies, 0.99),
                "max": round(max(api_latencies), 3) if api_latencies else None,
            },
            "rule_evaluation_ms": {
                "average": round(statistics.fmean(eval_latencies), 3) if eval_latencies else None,
                "p95": percentile(eval_latencies, 0.95),
                "max": round(max(eval_latencies), 3) if eval_latencies else None,
            },
            "process_cpu_percent": {
                "average": round(statistics.fmean(cpu_samples), 3) if cpu_samples else None,
                "max": round(max(cpu_samples), 3) if cpu_samples else None,
                "p95": percentile(cpu_samples, 0.95),
            },
            "process_rss_bytes": {
                "average": round(statistics.fmean(ram_samples)) if ram_samples else None,
                "max": max(ram_samples) if ram_samples else None,
            },
            "database_bytes_before": db_before,
            "database_bytes_after": db_after,
            "database_bytes_delta": db_after - db_before,
            "wal_bytes_before": wal_before,
            "wal_bytes_after": wal_after,
            "wal_bytes_delta": wal_after - wal_before,
            "host_metric_rows": host_rows,
            "service_observation_rows": service_rows,
            "incident_rows": incidents,
            "notification_rows": notifications,
            "delivery_rows": deliveries,
            "active_duplicate_groups": len(active_duplicate_groups),
            "pending_delivery_rows": outbox_pending,
            "limitations": [
                "Synthetic data and local Windows process measurements; "
                "not an Ubuntu host or real service benchmark.",
                "External Telegram/ntfy delivery disabled; network latency/failure "
                "tested with mocked transport unit tests.",
                "No Docker Collector, GPU, or operating services used.",
            ],
        }
    (output / "phase5-soak.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    write_markdown(result, output / "phase5-soak.md")
    return result


def write_markdown(result: dict, path: Path) -> None:
    markdown = [
        "# Phase 5 격리 soak 결과",
        "",
        f"- 실제 실행 시간: {result['duration_seconds']}초 "
        f"(요청 {result['requested_duration_seconds']}초)",
        f"- 단계별 5초 표본: `{json.dumps(result['scenario_samples'], ensure_ascii=False)}`",
        f"- 개별 API 요청/실패: {result['api_requests']}/{result['api_failures']}",
        f"- HTTP 상태 코드: `{json.dumps(result['api_status_counts'], ensure_ascii=False)}`",
        "- 개별 API 지연 평균/p95/p99/max: "
        f"{result['api_ms']['average']}/{result['api_ms']['p95']}/"
        f"{result['api_ms']['p99']}/{result['api_ms']['max']} ms",
        "- 규칙 평가 평균/p95/max: "
        f"{result['rule_evaluation_ms']['average']}/{result['rule_evaluation_ms']['p95']}/"
        f"{result['rule_evaluation_ms']['max']} ms",
        "- 프로세스 CPU 평균/p95/max: "
        f"{result['process_cpu_percent']['average']}/{result['process_cpu_percent']['p95']}/"
        f"{result['process_cpu_percent']['max']}%",
        "- 프로세스 RSS 평균/max: "
        f"{result['process_rss_bytes']['average']}/{result['process_rss_bytes']['max']} bytes",
        "- SQLite DB before/after/delta: "
        f"{result['database_bytes_before']}/{result['database_bytes_after']}/"
        f"{result['database_bytes_delta']} bytes",
        "- SQLite WAL before/after/delta: "
        f"{result['wal_bytes_before']}/{result['wal_bytes_after']}/"
        f"{result['wal_bytes_delta']} bytes",
        "- 행 수: "
        f"HostMetric {result['host_metric_rows']}, "
        f"ServiceObservation {result['service_observation_rows']}, "
        f"Incident {result['incident_rows']}, Notification {result['notification_rows']}, "
        f"Delivery {result['delivery_rows']}, pending {result['pending_delivery_rows']}",
        f"- 활성 중복 사건 그룹: {result['active_duplicate_groups']}",
        "- 외부 Telegram/ntfy 전송과 운영 서비스를 사용하지 않았습니다.",
    ]
    path.write_text("\n".join(markdown) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration-seconds", type=int, default=900)
    parser.add_argument("--output", type=Path, default=Path("artifacts/verification/phase5"))
    arguments = parser.parse_args()
    print(json.dumps(run(arguments.duration_seconds, arguments.output), indent=2))
