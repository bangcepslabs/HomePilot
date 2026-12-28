"""Start a disposable localhost FastAPI/SQLite instance for Phase 7 browser E2E."""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path

import uvicorn
from fastapi import HTTPException, Request


def main() -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    from homepilot.core.auth import hash_password
    from homepilot.core.config import Settings
    from homepilot.db.models import Admin, Base
    from homepilot.main import create_app

    database_url = os.environ["HOMEPILOT_DATABASE_URL"]
    username = os.environ["HOMEPILOT_E2E_USERNAME"]
    password = os.environ["HOMEPILOT_E2E_PASSWORD"]
    settings = Settings(
        _env_file=None,
        environment="test",
        bind_host="127.0.0.1",
        port=8094,
        database_url=database_url,
        collection_mode="LOCAL_PROCESS",
        collection_interval_seconds=5,
        analysis_enabled=True,
        analysis_interval_seconds=10,
        analysis_min_samples=10,
        ai_provider="RULE",
        ai_daily_call_limit=3,
        ai_target_cooldown_minutes=0,
        session_cookie_secure=False,
    )
    app = create_app(settings, initialize_schema=True)
    Base.metadata.create_all(app.state.engine)
    with app.state.session_factory.begin() as session:
        session.add(Admin(username=username, password_hash=hash_password(password)))
    shutdown_token = os.environ["HOMEPILOT_E2E_SHUTDOWN_TOKEN"]
    server = uvicorn.Server(
        uvicorn.Config(
            app,
            host=settings.bind_host,
            port=settings.port,
            access_log=False,
            log_config=None,
        )
    )

    async def shutdown(request: Request):
        if not secrets.compare_digest(
            request.headers.get("X-Phase7-Test-Shutdown", ""), shutdown_token
        ):
            raise HTTPException(status_code=403, detail="Test shutdown token required")
        server.should_exit = True
        return {"status": "stopping"}

    app.add_api_route("/__phase7/shutdown", shutdown, methods=["POST"], include_in_schema=False)
    try:
        server.run()
    finally:
        app.state.engine.dispose()


if __name__ == "__main__":
    main()
