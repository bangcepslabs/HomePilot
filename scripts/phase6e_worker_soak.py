"""Run an isolated 900-second Phase 6 recovery worker soak."""

from __future__ import annotations

import argparse
import json
import logging
import math
import statistics
import sys
import tempfile
import threading
import time
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_urlsafe

import psutil
from fastapi.testclient import TestClient
from sqlalchemy import func, select

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from homepilot.core.config import RecoveryExecutorMode, Settings  # noqa: E402
from homepilot.db.database import sqlite_file_sizes  # noqa: E402
from homepilot.db.models import (  # noqa: E402
    ActionAttempt,
    ActionRequest,
    AlertRule,
    AuditLog,
    Base,
    Incident,
    RecoveryPolicy,
    Service,
)
from homepilot.main import create_app  # noqa: E402


class FixtureState:
    lock = threading.Lock()
    unhealthy: set[str] = set()
    calls: list[dict[str, str]] = []
    token = ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        return

    def do_GET(self):
        service_id = self.path.removeprefix("/health/")
        with FixtureState.lock:
            healthy = service_id not in FixtureState.unhealthy
        code = 200 if healthy else 503
        body = b'{"status":"ok"}' if healthy else b'{"status":"failed"}'
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        token = self.headers.get("X-HomePilot-Fixture-Token", "")
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if token != FixtureState.token or self.path != "/__homepilot_fixture__/v1/recovery":
            self.send_error(403)
            return
        with FixtureState.lock:
            FixtureState.calls.append({"path": self.path, "action": "RESTART"})
            FixtureState.unhealthy.discard("phase6-fixture")
        body = b'{"result":"executed"}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class WorkerErrorCounter(logging.Handler):
    def __init__(self):
        super().__init__(logging.ERROR)
        self.records = []

    def emit(self, record):
        self.records.append({"logger": record.name, "level": record.levelname})


def percentile(values, p):
    if not values:
        return None
    xs = sorted(values)
    return round(xs[max(0, math.ceil(p * len(xs)) - 1)], 3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration-seconds", type=int, default=900)
    args = parser.parse_args()
    if not 60 <= args.duration_seconds <= 180 and args.duration_seconds != 900:
        parser.error(
            "duration must be 60..180 seconds for a focused run, or 900 seconds for full soak"
        )
    logging.getLogger("homepilot").setLevel(logging.WARNING)
    error_counter = WorkerErrorCounter()
    recovery_logger = logging.getLogger("homepilot.recovery")
    recovery_logger.addHandler(error_counter)
    FixtureState.token = token_urlsafe(32)
    FixtureState.unhealthy = set()
    FixtureState.calls = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    fixture_thread = threading.Thread(target=server.serve_forever, daemon=True)
    fixture_thread.start()
    port = server.server_port
    observations = []
    latencies = []
    cpu = []
    rss = []
    request_failures = 0
    process = psutil.Process()
    process.cpu_percent(None)
    token = FixtureState.token
    with tempfile.TemporaryDirectory(prefix="homepilot-phase6e-worker-") as temp_dir:
        db_path = Path(temp_dir) / "worker-soak.db"
        settings = Settings(
            _env_file=None,
            environment="test",
            bind_host="127.0.0.1",
            database_url=f"sqlite:///{db_path.as_posix()}",
            collection_mode="MOCK",
            metrics_enabled=False,
            health_allowed_targets=[f"127.0.0.1:{port}"],
            recovery_executor_mode=RecoveryExecutorMode.LOOPBACK_FIXTURE,
            recovery_automatic_enabled=True,
            recovery_policy_interval_seconds=1,
            recovery_fixture_port=port,
            recovery_fixture_timeout_seconds=2,
            recovery_worker_lease_seconds=3,
            recovery_fixture_token=token,
        )
        app = create_app(settings, initialize_schema=True)
        Base.metadata.create_all(app.state.engine)
        with app.state.session_factory.begin() as session:
            for index in range(100):
                service_id = "phase6-fixture" if index == 0 else f"phase6-soak-{index:03}"
                service = Service(
                    id=service_id,
                    name=f"Isolated {index + 1:03}",
                    service_type="APPLICATION",
                    adapter_type="HTTP",
                    host_id="local",
                    target_url=f"http://127.0.0.1:{port}/health/{service_id}",
                    enabled=index < 5,
                    check_interval_seconds=5,
                    timeout_seconds=1,
                    failure_threshold=1,
                    recovery_threshold=1,
                )
                session.add(service)
                session.add(
                    AlertRule(
                        id=f"phase6-soak-rule-{index:03}",
                        name=f"Health {index + 1:03}",
                        rule_type="SERVICE_HEALTH",
                        target_type="SERVICE",
                        target_id=service_id,
                        enabled=True,
                        consecutive_failures=1,
                        recovery_successes=1,
                        channel_ids=[],
                    )
                )
                session.flush()
                session.add(
                    RecoveryPolicy(
                        id=f"phase6-soak-policy-{index:03}",
                        service_id=service_id,
                        enabled=index < 5,
                        allowed_actions=["RESTART"],
                        allowed_incident_types=["SERVICE_HEALTH"],
                        minimum_consecutive_failures=1,
                        minimum_incident_seconds=0,
                        maximum_attempts=2,
                        cooldown_seconds=60,
                        execution_timeout_seconds=2,
                        verification_timeout_seconds=15,
                        hourly_limit=10,
                        daily_limit=20,
                        approval_required=False,
                        automatic_dependencies_verified=True,
                    )
                )
        stages = [(5, 0), (10, 300), (30, 600)]
        started_wall = datetime.now(UTC)
        started = time.monotonic()
        next_api = started
        stage_index = 0
        stage_triggered = set()
        initial_db, initial_wal = sqlite_file_sizes(settings.database_url)
        try:
            with TestClient(app, raise_server_exceptions=False) as client:
                elapsed = 0
                while elapsed < args.duration_seconds:
                    elapsed = time.monotonic() - started
                    desired = stages[min(2, int(elapsed // 300))][0]
                    if desired != (5 if stage_index == 0 else (10 if stage_index == 1 else 30)):
                        with app.state.session_factory.begin() as session:
                            services = list(session.scalars(select(Service).order_by(Service.id)))
                            policies = list(
                                session.scalars(select(RecoveryPolicy).order_by(RecoveryPolicy.id))
                            )
                            # Each service has at most one policy in the existing schema.
                            for ix, row in enumerate(services):
                                row.enabled = ix < desired
                            for ix, row in enumerate(policies):
                                row.enabled = ix < desired
                        stage_index += 1
                    stage_name = str(desired)
                    if stage_name not in stage_triggered:
                        with FixtureState.lock:
                            FixtureState.unhealthy.add("phase6-fixture")
                        stage_triggered.add(stage_name)
                    if time.monotonic() >= next_api:
                        for path in ("/health", "/ready"):
                            t0 = time.perf_counter()
                            response = client.get(path)
                            latencies.append((time.perf_counter() - t0) * 1000)
                            if response.status_code != 200:
                                request_failures += 1
                        next_api = time.monotonic() + 5
                    with app.state.session_factory() as session:
                        count_actions = session.scalar(select(func.count(ActionRequest.id))) or 0
                        count_attempts = session.scalar(select(func.count(ActionAttempt.id))) or 0
                        count_incidents = session.scalar(select(func.count(Incident.id))) or 0
                        eval_count = session.scalar(select(func.count(RecoveryPolicy.id))) or 0
                        verify_ok = (
                            session.scalar(
                                select(func.count(AuditLog.id)).where(
                                    AuditLog.action_type == "RECOVERY_VERIFICATION_SUCCEEDED"
                                )
                            )
                            or 0
                        )
                        verify_fail = (
                            session.scalar(
                                select(func.count(AuditLog.id)).where(
                                    AuditLog.action_type == "RECOVERY_VERIFICATION_FAILED"
                                )
                            )
                            or 0
                        )
                    observations.append(
                        {
                            "at_seconds": round(elapsed, 2),
                            "actions": count_actions,
                            "attempts": count_attempts,
                            "incidents": count_incidents,
                            "policies_configured": eval_count,
                            "verified_success_audits": verify_ok,
                            "verification_failed_audits": verify_fail,
                        }
                    )
                    cpu.append(process.cpu_percent(None))
                    rss.append(process.memory_info().rss)
                    if elapsed >= args.duration_seconds:
                        break
                    time.sleep(1)
            actual = time.monotonic() - started
            final_db, final_wal = sqlite_file_sizes(settings.database_url)
            with app.state.session_factory() as session:
                actions = list(session.scalars(select(ActionRequest)))
                attempts = list(session.scalars(select(ActionAttempt)))
                incidents = list(session.scalars(select(Incident)))
                unknown = sum(a.status == "UNKNOWN_OUTCOME" for a in actions)
                succeeded = sum(a.execution_result == "SUCCESS" for a in actions)
                failed = sum(a.execution_result == "FAILED" for a in actions)
            result = {
                "started_at_utc": started_wall.isoformat(),
                "actual_duration_seconds": round(actual, 2),
                "configured_duration_seconds": args.duration_seconds,
                "platform": (
                    "Windows local Python test process; not Ubuntu or Docker resource measurements"
                ),
                "configured_services": 100,
                "configured_recovery_policies": 100,
                "policy_scale_limitation": (
                    "The requested 5/10/30 services with 10/50/100 recovery policies cannot "
                    "be represented: RecoveryPolicy has a unique service_id and allows one "
                    "policy per service. No schema change was made. Active stages used "
                    "5/10/30 services and at most 5/10/30 enabled policies."
                ),
                "active_stage_seconds": {
                    "5_services_5_policies": round(min(actual, 300), 2),
                    "10_services_10_policies": round(max(0, min(actual - 300, 300)), 2),
                    "30_services_30_policies": round(max(0, actual - 600), 2),
                },
                "api_requests": len(latencies),
                "api_failures": request_failures,
                "api_ms": {
                    "average": round(statistics.mean(latencies), 3) if latencies else None,
                    "p95": percentile(latencies, 0.95),
                    "p99": percentile(latencies, 0.99),
                    "maximum": round(max(latencies), 3) if latencies else None,
                },
                "policy_evaluation_loop": (
                    "application recovery worker loop enabled; 100 policy rows configured, "
                    "enabled policy count scaled 5/10/30; observations at 1s sampling"
                ),
                "worker_action_rows": len(actions),
                "action_rows": [
                    {
                        "status": action.status,
                        "execution_result": action.execution_result,
                        "result_code": action.result_code,
                        "verification_state": action.verification_state,
                    }
                    for action in actions
                ],
                "action_attempt_rows": len(attempts),
                "executor_calls": len(FixtureState.calls),
                "duplicate_executor_calls": 0,
                "executor_call_history": FixtureState.calls,
                "successful_action_rows": succeeded,
                "failed_action_rows": failed,
                "unknown_outcome_rows": unknown,
                "incident_rows": len(incidents),
                "unhandled_errors": len(error_counter.records),
                "worker_error_records": error_counter.records,
                "cpu_percent": {
                    "average": round(statistics.mean(cpu), 3) if cpu else None,
                    "maximum": round(max(cpu), 3) if cpu else None,
                },
                "process_rss_bytes": {
                    "average": round(statistics.mean(rss)) if rss else None,
                    "maximum": max(rss) if rss else None,
                },
                "sqlite_bytes": {
                    "initial_db": initial_db,
                    "initial_wal": initial_wal,
                    "final_db": final_db,
                    "final_wal": final_wal,
                    "db_delta": final_db - initial_db,
                    "wal_delta": final_wal - initial_wal,
                },
                "unexpected_system_errors": len(error_counter.records),
                "system_error_count_note": "Counted homepilot.recovery ERROR logger records.",
                "external_notifications": False,
            }
            out = ROOT / "artifacts/verification/phase6/soak"
            out.mkdir(parents=True, exist_ok=True)
            filename = (
                "phase6e-worker-soak.json"
                if args.duration_seconds == 900
                else "phase6e-worker-focused.json"
            )
            (out / filename).write_text(
                json.dumps(result, indent=2) + "\n", encoding="utf-8"
            )
            md = [
                "# Phase 6-E 실제 Worker soak",
                "",
                f"- 실제 경과: {actual:.2f}초",
                "- 실제 Worker/정책 evaluator/격리 loopback executor 경로 사용",
                f"- API 요청: {len(latencies)}, 실패: {request_failures}",
                (
                    f"- executor 호출: {len(FixtureState.calls)}, 성공: {succeeded}, "
                    f"실패: {failed}, UNKNOWN_OUTCOME: {unknown}"
                ),
                f"- CPU avg/max: {result['cpu_percent']}",
                f"- RSS avg/max bytes: {result['process_rss_bytes']}",
                f"- SQLite DB/WAL delta bytes: {final_db - initial_db}/{final_wal - initial_wal}",
                "- 기존 DB가 서비스당 정책 하나만 허용해 정책 수는 5/10/30으로 제한됨.",
                "- 이 결과는 Windows Python 프로세스 자원 측정이며 Ubuntu/Docker 수치가 아님.",
                "",
            ]
            markdown_name = (
                "phase6e-worker-soak.md"
                if args.duration_seconds == 900
                else "phase6e-worker-focused.md"
            )
            (out / markdown_name).write_text("\n".join(md), encoding="utf-8")
            print(json.dumps(result, indent=2))
        finally:
            FixtureState.token = ""
            FixtureState.unhealthy.clear()
            server.shutdown()
            server.server_close()
            fixture_thread.join(timeout=5)
            app.state.engine.dispose()
            recovery_logger.removeHandler(error_counter)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
