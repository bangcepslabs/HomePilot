from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command


def test_initial_migration_creates_and_drops_phase_one_schema(tmp_path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert {"hosts", "host_metrics", "admins", "auth_sessions", "login_throttles"} <= set(
            inspector.get_table_names()
        )
        indexes = {item["name"] for item in inspector.get_indexes("host_metrics")}
        assert "ix_host_metrics_host_measured" in indexes
        assert "ix_host_metrics_measured" in indexes
    finally:
        engine.dispose()

    command.downgrade(config, "base")
    engine = create_engine(database_url)
    try:
        assert "host_metrics" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()
