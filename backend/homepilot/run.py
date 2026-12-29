from pathlib import Path

import uvicorn
from alembic.config import Config

from alembic import command
from homepilot.core.config import get_settings
from homepilot.core.logging import configure_logging
from homepilot.db.database import prepare_sqlite_directory


def main() -> None:
    settings = get_settings()
    configure_logging()
    prepare_sqlite_directory(settings.database_url)
    root = Path(__file__).resolve().parents[2]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    command.upgrade(config, "head")
    uvicorn.run(
        "homepilot.main:app",
        host=settings.bind_host,
        port=settings.port,
        access_log=False,
        log_config=None,
        proxy_headers=bool(settings.trusted_proxy_ips),
        forwarded_allow_ips=",".join(settings.trusted_proxy_ips)
        if settings.trusted_proxy_ips
        else "127.0.0.1",
    )


if __name__ == "__main__":
    main()
