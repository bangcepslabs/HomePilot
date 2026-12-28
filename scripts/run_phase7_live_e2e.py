"""Run the actual browser-to-FastAPI Phase 7 flow with ephemeral credentials and SQLite."""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="phase7-live-e2e-", dir=ROOT / "data") as temporary:
        database = Path(temporary) / "homepilot.sqlite"
        env = os.environ.copy()
        env.update(
            {
                "HOMEPILOT_DATABASE_URL": f"sqlite:///{database.as_posix()}",
                "HOMEPILOT_E2E_USERNAME": "phase7-e2e-admin",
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
            ready = False
            deadline = time.monotonic() + 40
            while time.monotonic() < deadline and server.poll() is None:
                try:
                    with urllib.request.urlopen(
                        "http://127.0.0.1:8094/ready", timeout=1
                    ) as response:
                        ready = response.status == 200
                    if ready:
                        break
                except (OSError, urllib.error.URLError):
                    time.sleep(0.5)
            if not ready:
                print("isolated HomePilot backend did not become ready")
                return 1
            result = subprocess.run(
                [
                    "npm.cmd",
                    "exec",
                    "playwright",
                    "test",
                    "--",
                    "--grep",
                    "live Phase 7 AI analysis flow",
                ],
                cwd=FRONTEND,
                env=env,
                check=False,
            )
            return result.returncode
        finally:
            try:
                request = urllib.request.Request(
                    "http://127.0.0.1:8094/__phase7/shutdown",
                    method="POST",
                    headers={"X-Phase7-Test-Shutdown": env["HOMEPILOT_E2E_SHUTDOWN_TOKEN"]},
                )
                with urllib.request.urlopen(request, timeout=2):
                    pass
            except (OSError, urllib.error.URLError):
                pass
            try:
                server.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
