"""Run a browser-to-FastAPI Phase 6 smoke test with an isolated temporary SQLite DB."""

import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from homepilot.core.auth import hash_password  # noqa: E402
from homepilot.core.config import Settings  # noqa: E402
from homepilot.db.models import Admin, Base, Host, Service, ServiceObservation  # noqa: E402
from homepilot.main import create_app  # noqa: E402


def main() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8094))
    with tempfile.TemporaryDirectory(prefix="homepilot-phase6-live-") as temporary:
        password = token_urlsafe(30)
        settings = Settings(
            _env_file=None,
            environment="test",
            bind_host="127.0.0.1",
            port=8094,
            database_url=f"sqlite:///{(Path(temporary) / 'phase6.db').as_posix()}",
            collection_mode="MOCK",
            metrics_enabled=False,
            session_cookie_secure=False,
            recovery_executor_mode="DISABLED",
        )
        app = create_app(settings, initialize_schema=True)
        Base.metadata.create_all(app.state.engine)
        observed_at = datetime.now(UTC) - timedelta(minutes=5)
        with app.state.session_factory.begin() as session:
            session.add(Host(id="local"))
            session.add(Admin(username="phase6-live-admin", password_hash=hash_password(password)))
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=8094, log_level="warning", access_log=False)
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:8094/ready", timeout=1
                    ) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(0.2)
            else:
                raise RuntimeError("temporary HomePilot API did not become ready")
            monitor = app.state.service_monitor_task
            stopped = threading.Event()

            def stop_monitor() -> None:
                monitor.add_done_callback(lambda _task: stopped.set())
                monitor.cancel()

            monitor.get_loop().call_soon_threadsafe(stop_monitor)
            if not stopped.wait(timeout=5):
                raise RuntimeError("isolated service monitor did not pause")
            with app.state.session_factory.begin() as session:
                session.add(
                    Service(
                        id="phase6-fixture",
                        name="Phase 6 isolated fixture",
                        service_type="APPLICATION",
                        adapter_type="HTTP",
                        host_id="local",
                        enabled=True,
                        check_interval_seconds=5,
                    )
                )
                session.add(
                    ServiceObservation(
                        service_id="phase6-fixture",
                        observed_at=observed_at,
                        execution_state="RUNNING",
                        health_state="HEALTHY",
                        task_state="UNKNOWN",
                        source="MOCK",
                        quality="MOCK",
                        consecutive_failures=0,
                    )
                )
            child_env = os.environ.copy()
            child_env.update(
                {
                    "HOMEPILOT_PHASE6_E2E_USERNAME": "phase6-live-admin",
                    "HOMEPILOT_PHASE6_E2E_PASSWORD": password,
                    "CI": "1",
                }
            )
            return subprocess.run(
                [
                    "cmd.exe",
                    "/c",
                    "npm.cmd",
                    "run",
                    "e2e",
                    "--",
                    "--config=playwright.phase6-live.config.ts",
                ],
                cwd=ROOT / "frontend",
                env=child_env,
                timeout=180,
                check=False,
            ).returncode
        finally:
            password = ""
            server.should_exit = True
            thread.join(timeout=10)
            app.state.engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
