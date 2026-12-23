"""Run browser-to-FastAPI Phase 5 checks with a temporary SQLite database."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_urlsafe

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from homepilot.core.auth import hash_password  # noqa: E402
from homepilot.core.config import Settings  # noqa: E402
from homepilot.db.database import make_engine, make_session_factory  # noqa: E402
from homepilot.db.models import Admin, AuthSession, Base, Host, ServiceObservation  # noqa: E402
from homepilot.main import create_app  # noqa: E402
from homepilot.services.engine import service_monitor_loop  # noqa: E402


def main() -> int:
    for port in (8094, 18095):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))

    with tempfile.TemporaryDirectory(prefix="homepilot-phase5-live-") as temporary:
        db_path = Path(temporary) / "phase5-live.db"
        settings = Settings(
            _env_file=None,
            environment="test",
            bind_host="127.0.0.1",
            port=8094,
            database_url=f"sqlite:///{db_path.as_posix()}",
            collection_mode="MOCK",
            metrics_enabled=False,
            session_cookie_secure=False,
            external_notifications_enabled=False,
            health_allowed_targets=["127.0.0.1:18095"],
            notification_allowed_hosts=["1.1.1.1"],
        )
        engine = make_engine(settings)
        Base.metadata.create_all(engine)
        factory = make_session_factory(engine)
        password = token_urlsafe(32)
        with factory.begin() as session:
            session.add(Host(id=settings.host_id))
            session.add(Admin(username="phase5-live-admin", password_hash=hash_password(password)))

        class FixtureHandler(BaseHTTPRequestHandler):
            healthy = True

            def log_message(self, *_args):
                return

            def do_GET(self):
                if self.path == "/health":
                    self.send_response(200 if self.healthy else 503)
                    self.end_headers()
                    self.wfile.write(b"ok" if self.healthy else b"unavailable")
                    return
                self.send_error(404)

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
                if self.path == "/control/health":
                    type(self).healthy = bool(payload["healthy"])
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path == "/control/expire-session":
                    token_hash = str(payload["token_hash"])
                    with factory.begin() as session:
                        row = session.get(AuthSession, token_hash)
                        if row is None:
                            self.send_error(404)
                            return
                        row.expires_at = datetime.now(UTC) - timedelta(seconds=5)
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path == "/control/stale":
                    with factory.begin() as session:
                        rows = session.query(ServiceObservation).filter_by(
                            service_id=str(payload["service_id"])
                        ).all()
                        if not rows:
                            self.send_error(404)
                            return
                        stale_at = datetime.now(UTC) - timedelta(minutes=5)
                        for row in rows:
                            row.observed_at = stale_at
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path == "/control/pause-service-monitor":
                    task = type(self).app.state.service_monitor_task
                    finished = threading.Event()

                    def cancel_monitor():
                        task.add_done_callback(lambda _task: finished.set())
                        task.cancel()

                    task.get_loop().call_soon_threadsafe(cancel_monitor)
                    if not finished.wait(timeout=5):
                        self.send_error(504)
                        return
                    self.send_response(204)
                    self.end_headers()
                    return
                if self.path == "/control/resume-service-monitor":
                    loop = type(self).app.state.service_monitor_task.get_loop()
                    created = threading.Event()

                    def start_monitor():
                        type(self).app.state.service_monitor_task = loop.create_task(
                            service_monitor_loop(type(self).app), name="service-monitor-e2e"
                        )
                        created.set()

                    loop.call_soon_threadsafe(start_monitor)
                    if not created.wait(timeout=5):
                        self.send_error(504)
                        return
                    self.send_response(204)
                    self.end_headers()
                    return
                self.send_error(404)

        fixture = ThreadingHTTPServer(("127.0.0.1", 18095), FixtureHandler)
        fixture_thread = threading.Thread(target=fixture.serve_forever, daemon=True)
        fixture_thread.start()
        engine.dispose()

        app = create_app(settings)
        FixtureHandler.app = app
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

            child_env = os.environ.copy()
            child_env.update(
                {
                    "HOMEPILOT_PHASE5_E2E_USERNAME": "phase5-live-admin",
                    "HOMEPILOT_PHASE5_E2E_PASSWORD": password,
                    "HOMEPILOT_PHASE5_E2E_DATABASE": str(db_path),
                    "HOMEPILOT_PHASE5_FIXTURE_URL": "http://127.0.0.1:18095",
                    "HOMEPILOT_PHASE5_E2E_PYTHON": sys.executable,
                    "PYTHONPATH": str(ROOT / "backend"),
                }
            )
            command = [
                "cmd.exe",
                "/c",
                "npm.cmd",
                "run",
                "e2e",
                "--",
                "--config=playwright.phase5-live.config.ts",
            ]
            completed = subprocess.run(command, cwd=ROOT / "frontend", env=child_env, timeout=360)
            return completed.returncode
        finally:
            password = ""
            server.should_exit = True
            thread.join(timeout=10)
            fixture.shutdown()
            fixture.server_close()
            fixture_thread.join(timeout=5)
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
