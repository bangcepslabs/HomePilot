"""Run one real browser recovery flow against isolated loopback services."""

import hashlib
import json
import logging
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import replace
from datetime import UTC, datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from secrets import token_urlsafe

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from homepilot.core.auth import hash_password  # noqa: E402
from homepilot.core.config import Settings  # noqa: E402
from homepilot.db.models import ActionRequest, Admin, Base  # noqa: E402
from homepilot.main import create_app  # noqa: E402
from homepilot.services import engine as service_engine  # noqa: E402
from homepilot.services.adapters import AdapterObservation  # noqa: E402
from homepilot.services.executor_boundary import (  # noqa: E402
    ExecutorAllowlist,
    ExecutorRequestGuard,
    SignedControllerApprovalVerifier,
    SQLiteReplayStore,
)
from homepilot.services.executor_transport import GuardedExecutorHTTPHandler  # noqa: E402

API_PORT = int(os.environ.get("HOMEPILOT_PHASE6_API_PORT", "8094"))
FRONTEND_PORT = int(os.environ.get("HOMEPILOT_PHASE6_FRONTEND_PORT", "5173"))


class FixtureHandler(GuardedExecutorHTTPHandler):
    token = ""
    healthy = True
    recover = True
    task_state = "IDLE"
    task_states = {}
    stale_service_ids = set()
    calls = 0
    lock = threading.Lock()

    def do_GET(self):
        if self.path != "/health":
            self.send_response(404)
            self.end_headers()
            return
        with type(self).lock:
            healthy = type(self).healthy
        self.send_response(200 if healthy else 503)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        if self.path == "/__test_control":
            if self.headers.get("X-Test-Control") != type(self).token:
                self.send_response(403)
                self.end_headers()
                return
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
            task_states = payload.get("task_states")
            stale_service_ids = payload.get("stale_service_ids")
            allowed_service_ids = {
                "phase8-office-fixture",
                "phase8-office-idle-fixture",
                "phase8-office-added-fixture",
            }
            if task_states is not None and (
                not isinstance(task_states, dict)
                or set(task_states) - allowed_service_ids
                or any(
                    value not in ("IDLE", "RUNNING", "SUCCESS")
                    for value in task_states.values()
                )
            ):
                self.send_response(422)
                self.end_headers()
                return
            if stale_service_ids is not None and (
                not isinstance(stale_service_ids, list)
                or set(stale_service_ids) - allowed_service_ids
            ):
                self.send_response(422)
                self.end_headers()
                return
            with type(self).lock:
                type(self).healthy = bool(payload["healthy"])
                type(self).recover = bool(payload["recover"])
                if "task_state" in payload:
                    if payload["task_state"] not in {"IDLE", "RUNNING", "SUCCESS"}:
                        self.send_response(422)
                        self.end_headers()
                        return
                    type(self).task_state = payload["task_state"]
                if task_states is not None:
                    type(self).task_states = dict(task_states)
                if stale_service_ids is not None:
                    type(self).stale_service_ids = set(stale_service_ids)
            self.send_response(204)
            self.end_headers()
            return
        return super().do_POST()

    def execute_envelope(self, _envelope):
        with type(self).lock:
            type(self).calls += 1
            recover = type(self).recover
            if recover:
                type(self).healthy = True
        return "executed" if recover else "failed"

    def log_message(self, _format, *_args):
        return


class ErrorCounter(logging.Handler):
    def __init__(self):
        super().__init__(level=logging.ERROR)
        self.records = []

    def emit(self, record):
        if record.name.startswith("homepilot"):
            self.records.append(
                {"logger": record.name, "error_type": getattr(record, "error_type", None)}
            )


def require_free(port: int) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", port))


def main() -> int:
    scenario = os.environ.get("HOMEPILOT_PHASE6_SCENARIO") or (
        sys.argv[1] if len(sys.argv) > 1 else ""
    )
    if scenario not in {"manual", "automatic", "circuit", "office"}:
        raise SystemExit("usage: phase6e_browser_recovery.py manual|automatic|circuit|office")
    require_free(API_PORT)
    require_free(FRONTEND_PORT)
    FixtureHandler.token = token_urlsafe(36)
    FixtureHandler.healthy = True
    FixtureHandler.recover = scenario != "circuit"
    FixtureHandler.task_state = "IDLE"
    FixtureHandler.task_states = {}
    FixtureHandler.stale_service_ids = set()
    FixtureHandler.calls = 0
    fixture = ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
    fixture_thread = threading.Thread(target=fixture.serve_forever, daemon=True)
    fixture_thread.start()
    error_counter = ErrorCounter()
    recovery_logger = logging.getLogger("homepilot.recovery")
    recovery_logger.addHandler(error_counter)
    with tempfile.TemporaryDirectory(prefix=f"homepilot-phase6e-{scenario}-") as temporary:
        password = token_urlsafe(32)
        settings = Settings(
            _env_file=None,
            environment="test",
            bind_host="127.0.0.1",
            port=API_PORT,
            database_url=f"sqlite:///{(Path(temporary) / 'isolated.db').as_posix()}",
            collection_mode="MOCK",
            metrics_enabled=False,
            session_cookie_secure=False,
            health_allowed_targets=[f"127.0.0.1:{fixture.server_port}"],
            recovery_executor_mode="LOOPBACK_FIXTURE",
            recovery_automatic_enabled=True,
            recovery_policy_interval_seconds=1,
            recovery_worker_lease_seconds=3,
            recovery_fixture_port=fixture.server_port,
            recovery_fixture_timeout_seconds=2,
            recovery_fixture_token=FixtureHandler.token,
        )
        target_fingerprint = hashlib.sha256(
            f"phase6-fixture|HTTP|http://127.0.0.1:{fixture.server_port}/health|local".encode()
        ).hexdigest()
        allowlist_path = Path(temporary) / "executor-allowlist.json"
        allowlist_path.write_text(
            json.dumps(
                [
                    {
                        "compose_project": settings.recovery_fixture_compose_project,
                        "service_id": "phase6-fixture",
                        "fingerprint": target_fingerprint,
                    }
                ]
            ),
            encoding="utf-8",
        )
        fixture.executor_guard = ExecutorRequestGuard(
            key=FixtureHandler.token.encode(),
            allowed_targets=ExecutorAllowlist.load(str(allowlist_path)).as_mapping(),
            replay_store=SQLiteReplayStore(str(Path(temporary) / "executor-replay.sqlite3")),
            approval_verifier=SignedControllerApprovalVerifier(),
        )
        app = create_app(settings, initialize_schema=True)
        original_observe_service = service_engine.observe_service

        async def observe_test_office_service(service, observe_settings):
            if service.id not in {"phase8-office-fixture", "phase8-office-idle-fixture"}:
                return await original_observe_service(service, observe_settings)
            with FixtureHandler.lock:
                healthy = FixtureHandler.healthy
                task_state = FixtureHandler.task_states.get(service.id)
                if task_state is None:
                    task_state = (
                        FixtureHandler.task_state
                        if service.id == "phase8-office-fixture"
                        else "IDLE"
                    )
            now = datetime.now(UTC)
            return AdapterObservation(
                source="TEST_FIXTURE",
                quality="TEST_FIXTURE",
                success=healthy,
                health_state="HEALTHY" if healthy else "UNHEALTHY",
                execution_state="RUNNING",
                task_state=task_state,
                task_name="격리 상태 전이 검증" if task_state == "RUNNING" else None,
                task_started_at=now if task_state == "RUNNING" else None,
                task_completed_at=now if task_state == "SUCCESS" else None,
            )

        async def observe_manual_fixture_service(service, observe_settings):
            observation = await original_observe_service(service, observe_settings)
            if service.id != "phase6-fixture":
                return observation
            with FixtureHandler.lock:
                task_state = FixtureHandler.task_state
            return replace(
                observation,
                task_state=task_state,
                task_name=None,
                task_started_at=None,
                task_completed_at=None,
            )

        if scenario == "office":
            service_engine.observe_service = observe_test_office_service
            original_next_due = service_engine._next_due

            def next_due_except_stale_fixture(service, latest):
                with FixtureHandler.lock:
                    paused = service.id in FixtureHandler.stale_service_ids
                return False if paused else original_next_due(service, latest)

            service_engine._next_due = next_due_except_stale_fixture
        elif scenario == "manual":
            service_engine.observe_service = observe_manual_fixture_service
        Base.metadata.create_all(app.state.engine)
        with app.state.session_factory.begin() as session:
            session.add(
                Admin(username="phase6e-isolated-admin", password_hash=hash_password(password))
            )
        server = uvicorn.Server(
            uvicorn.Config(
                app, host="127.0.0.1", port=API_PORT, log_level="warning", access_log=False
            )
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    import urllib.request

                    with urllib.request.urlopen(
                        f"http://127.0.0.1:{API_PORT}/ready", timeout=1
                    ) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("isolated API readiness failed")
            child_env = os.environ.copy()
            child_env.update(
                {
                    "HOMEPILOT_PHASE6_E2E_USERNAME": "phase6e-isolated-admin",
                    "HOMEPILOT_PHASE6_E2E_PASSWORD": password,
                    "HOMEPILOT_PHASE6_FIXTURE_PORT": str(fixture.server_port),
                    "HOMEPILOT_PHASE6_FIXTURE_TOKEN": FixtureHandler.token,
                    "HOMEPILOT_PHASE6_SCENARIO": scenario,
                    "HOMEPILOT_PHASE6_API_URL": f"http://127.0.0.1:{API_PORT}",
                    "HOMEPILOT_API_PROXY_TARGET": f"http://127.0.0.1:{API_PORT}",
                    "HOMEPILOT_PHASE6_FRONTEND_PORT": str(FRONTEND_PORT),
                    "HOMEPILOT_PHASE6_EVIDENCE_DIR": str(
                        Path(
                            os.environ.get(
                                "HOMEPILOT_PHASE6_EVIDENCE_DIR",
                                ROOT
                                / "artifacts"
                                / "verification"
                                / "phase6"
                                / "integration",
                            )
                        ).resolve()
                    ),
                    "CI": "1",
                }
            )
            npm_command = (
                ["cmd.exe", "/c", "npm.cmd"]
                if os.name == "nt"
                else ["npm"]
            )
            completed = subprocess.run(
                [
                    *npm_command,
                    "run",
                    "e2e",
                    "--",
                    "--config=playwright.phase6e-recovery.config.ts",
                ],
                cwd=ROOT / "frontend",
                env=child_env,
                timeout=210,
                check=False,
            )
            with app.state.session_factory() as session:
                actions = list(session.query(ActionRequest).order_by(ActionRequest.requested_at))
                result = {
                    "scenario": scenario,
                    "browser_exit_code": completed.returncode,
                    "action_states": [
                        {
                            "status": row.status,
                            "result_code": row.result_code,
                            "verification_state": row.verification_state,
                            "execution_mode": row.execution_mode,
                        }
                        for row in actions
                    ],
                    "executor_calls": FixtureHandler.calls,
                    "unexpected_worker_errors": error_counter.records,
                }
            evidence_dir = Path(
                os.environ.get(
                    "HOMEPILOT_PHASE6_EVIDENCE_DIR",
                    ROOT / "artifacts" / "verification" / "phase6" / "integration",
                )
            )
            out = evidence_dir / f"phase6e-{scenario}-browser.json"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(result, indent=2), encoding="utf-8")
            print(json.dumps(result, indent=2))
            return completed.returncode
        finally:
            password = ""
            server.should_exit = True
            thread.join(timeout=10)
            app.state.engine.dispose()
            if scenario == "office":
                service_engine.observe_service = original_observe_service
                service_engine._next_due = original_next_due
            fixture.shutdown()
            fixture.server_close()
            fixture_thread.join(timeout=5)
            recovery_logger.removeHandler(error_counter)


if __name__ == "__main__":
    raise SystemExit(main())
