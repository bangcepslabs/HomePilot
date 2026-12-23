from pathlib import Path

from alembic.config import Config
from sqlalchemy import create_engine, inspect

from alembic import command


def test_migrations_create_and_drop_current_schema(tmp_path) -> None:
    database_url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")
    engine = create_engine(database_url)
    try:
        inspector = inspect(engine)
        assert {
            "hosts",
            "host_metrics",
            "admins",
            "auth_sessions",
            "login_throttles",
            "services",
            "service_observations",
            "health_check_history",
            "service_events",
            "container_metrics",
            "host_metric_aggregates",
            "alert_rules",
            "alert_rule_states",
            "incidents",
            "notification_channels",
            "notifications",
            "notification_deliveries",
            "recovery_policies",
            "action_requests",
            "action_approvals",
            "action_attempts",
            "maintenance_windows",
            "audit_logs",
        } <= set(inspector.get_table_names())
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


def test_phase_one_database_upgrade_preserves_existing_host_data(tmp_path) -> None:
    from sqlalchemy import text

    database_url = f"sqlite:///{(tmp_path / 'upgrade.db').as_posix()}"
    root = Path(__file__).resolve().parents[1]
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "bd5b67a67b7f")
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO hosts (id, first_seen_at, last_seen_at) "
                    "VALUES ('fixture-host', '2026-12-18 00:00:00', '2026-12-18 00:00:00')"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            host_id = connection.execute(text("SELECT id FROM hosts")).scalar_one()
            assert host_id == "fixture-host"
            assert (
                connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                == "138d874eb9a8"
            )
            columns = {
                column["name"] for column in inspect(connection).get_columns("auth_sessions")
            }
            assert "last_reauthenticated_at" in columns
    finally:
        engine.dispose()
