"""Run browser-to-FastAPI Phase 5 checks with a temporary SQLite database."""

import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from secrets import token_urlsafe

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from homepilot.core.auth import hash_password  # noqa: E402
from homepilot.core.config import Settings  # noqa: E402
from homepilot.db.database import make_engine, make_session_factory  # noqa: E402
from homepilot.db.models import Admin, Base, Host  # noqa: E402
from homepilot.main import create_app  # noqa: E402


def main() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8094))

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
        engine.dispose()

        app = create_app(settings)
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
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
