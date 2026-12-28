"""Seed the last Phase 5 schema and prove the Phase 6 migration preserves rows."""

import json
import secrets
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, create_engine, func, select
from sqlalchemy.sql.sqltypes import JSON, Boolean, DateTime, Float, Integer, String

from alembic import command

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from homepilot.core.auth import hash_password  # noqa: E402
from homepilot.core.config import Settings  # noqa: E402
from homepilot.main import create_app  # noqa: E402

PHASE_5_REVISION = "f15a9c6e2d71"


def json_value(value):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, bytes):
        return value.hex()
    return value


def seed_row(connection, table, values, index):
    now = datetime(2026, 12, 28, 0, 0, tzinfo=UTC)
    row = {}
    for column in table.columns:
        if column.name in values or column.nullable or column.server_default is not None:
            continue
        if isinstance(column.type, DateTime):
            row[column.name] = now
        elif isinstance(column.type, Boolean):
            row[column.name] = True
        elif isinstance(column.type, Integer):
            row[column.name] = 1
        elif isinstance(column.type, Float):
            row[column.name] = 1.0
        elif isinstance(column.type, JSON):
            row[column.name] = (
                [] if column.name.endswith("ids") or "per_core" in column.name else {}
            )
        elif isinstance(column.type, String):
            row[column.name] = f"phase6e-{table.name}-{column.name}-{index}"
        else:
            row[column.name] = 1
    row.update(values)
    connection.execute(table.insert().values(**row))


def snapshot(connection, columns_by_table, ids_by_table):
    result = {}
    for table_name, selected_columns in columns_by_table.items():
        reflected = MetaData()
        reflected.reflect(connection, only=[table_name])
        table = reflected.tables[table_name]
        ids = ids_by_table[table_name]
        columns = [table.c[name] for name in selected_columns]
        rows = connection.execute(
            select(*columns).where(table.c.id.in_(ids))
            if "id" in table.c
            else select(*columns)
        ).mappings()
        result[table_name] = [
            {name: json_value(value) for name, value in row.items()}
            for row in rows
        ]
    return result


def main() -> int:
    now = datetime(2026, 12, 28, 0, 0, tzinfo=UTC)
    password = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory(prefix="homepilot-phase6e-migration-") as temporary:
        database_path = Path(temporary) / "phase5-to-phase6.db"
        database_url = f"sqlite:///{database_path.as_posix()}"
        config = Config(str(ROOT / "alembic.ini"))
        config.set_main_option("sqlalchemy.url", database_url)
        command.upgrade(config, PHASE_5_REVISION)

        engine = create_engine(database_url, connect_args={"check_same_thread": False})
        metadata = MetaData()
        metadata.reflect(engine)
        ids = {
            "admins": ["phase6e-admin"],
            "hosts": ["local"],
            "services": ["phase6e-disabled-service"],
            "host_metrics": ["phase6e-host-metric"],
            "host_metric_aggregates": [],
            "service_observations": ["phase6e-observation"],
            "alert_rules": ["phase6e-rule-open", "phase6e-rule-ack", "phase6e-rule-resolved"],
            "incidents": ["phase6e-open", "phase6e-ack", "phase6e-resolved"],
            "notification_channels": ["phase6e-channel"],
            "notifications": ["phase6e-notification-open", "phase6e-notification-resolved"],
            "notification_deliveries": ["phase6e-delivery"],
            "service_events": ["phase6e-event-failure", "phase6e-event-recovered"],
        }
        with engine.begin() as connection:
            seed_row(
                connection,
                metadata.tables["admins"],
                {
                    "id": ids["admins"][0],
                    "username": "phase6e-migration-admin",
                    "password_hash": hash_password(password),
                    "enabled": True,
                    "created_at": now,
                },
                1,
            )
            seed_row(
                connection,
                metadata.tables["hosts"],
                {"id": "local", "first_seen_at": now, "last_seen_at": now},
                1,
            )
            seed_row(
                connection,
                metadata.tables["services"],
                {
                    "id": ids["services"][0],
                    "name": "Phase 6E disabled migration fixture",
                    "service_type": "APPLICATION",
                    "host_id": "local",
                    "adapter_type": "HTTP",
                    "target_url": "http://127.0.0.1:9/health",
                    "enabled": False,
                },
                1,
            )
            seed_row(
                connection,
                metadata.tables["host_metrics"],
                {
                    "id": ids["host_metrics"][0],
                    "host_id": "local",
                    "measured_at": now,
                    "collection_mode": "MOCK",
                    "host_scope": "migration-fixture",
                    "collection_status": "SUCCESS",
                    "quality": "OBSERVED",
                },
                1,
            )
            aggregate = metadata.tables["host_metric_aggregates"]
            bucket_start = now.replace(second=0, microsecond=0)
            seed_row(
                connection,
                aggregate,
                {
                    "host_id": "local",
                    "resolution": "5m",
                    "bucket_start": bucket_start,
                    "observed_samples": 1,
                    "expected_samples": 1,
                    "missing_samples": 0,
                    "quality": "OBSERVED",
                    "cpu_valid_samples": 1,
                    "memory_valid_samples": 1,
                    "swap_valid_samples": 0,
                    "disk_valid_samples": 0,
                },
                1,
            )
            seed_row(
                connection,
                metadata.tables["service_observations"],
                {
                    "id": ids["service_observations"][0],
                    "service_id": ids["services"][0],
                    "observed_at": now,
                    "execution_state": "RUNNING",
                    "health_state": "HEALTHY",
                    "task_state": "UNKNOWN",
                    "source": "HTTP",
                    "quality": "OBSERVED",
                },
                1,
            )
            for index, rule_id in enumerate(ids["alert_rules"]):
                seed_row(
                    connection,
                    metadata.tables["alert_rules"],
                    {
                        "id": rule_id,
                        "name": f"Phase 6E migration rule {index}",
                        "rule_type": "SERVICE_HEALTH",
                        "target_type": "SERVICE",
                        "target_id": ids["services"][0],
                        "enabled": True,
                        "consecutive_failures": 1,
                        "recovery_successes": 2,
                        "channel_ids": [],
                    },
                    index,
                )
            for index, (incident_id, rule_id, status_value) in enumerate(
                zip(
                    ids["incidents"],
                    ids["alert_rules"],
                    ("OPEN", "ACKNOWLEDGED", "RESOLVED"),
                    strict=True,
                )
            ):
                seed_row(
                    connection,
                    metadata.tables["incidents"],
                    {
                        "id": incident_id,
                        "rule_id": rule_id,
                        "rule_name": f"Phase 6E migration incident {index}",
                        "target_type": "SERVICE",
                        "target_id": ids["services"][0],
                        "target_key": f"phase6e-migration-{index}",
                        "status": status_value,
                        "severity": "CRITICAL",
                        "first_seen_at": now - timedelta(minutes=5),
                        "last_observed_at": now,
                        "resolved_at": now if status_value == "RESOLVED" else None,
                        "cause": "isolated migration fixture",
                        "closure_reason": "RECOVERED" if status_value == "RESOLVED" else None,
                    },
                    index,
                )
            seed_row(
                connection,
                metadata.tables["notification_channels"],
                {
                    "id": ids["notification_channels"][0],
                    "name": "Internal migration fixture",
                    "channel_type": "IN_APP",
                    "enabled": True,
                    "config": {},
                },
                1,
            )
            for notification_id, incident_id in zip(
                ids["notifications"], ids["incidents"][:1] + ids["incidents"][2:], strict=True
            ):
                seed_row(
                    connection,
                    metadata.tables["notifications"],
                    {
                        "id": notification_id,
                        "incident_id": incident_id,
                        "notification_type": (
                            "TRIGGERED"
                            if incident_id == ids["incidents"][0]
                            else "RECOVERED"
                        ),
                        "severity": "CRITICAL" if incident_id == ids["incidents"][0] else "INFO",
                        "title": "Phase 6E migration fixture event",
                        "message": "Synthetic migration preservation sample",
                    },
                    1,
                )
            seed_row(
                connection,
                metadata.tables["notification_deliveries"],
                {
                    "id": ids["notification_deliveries"][0],
                    "notification_id": ids["notifications"][0],
                    "channel_id": ids["notification_channels"][0],
                    "status": "PENDING",
                    "attempts": 0,
                    "next_attempt_at": now,
                },
                1,
            )
            for index, event_id in enumerate(ids["service_events"]):
                seed_row(
                    connection,
                    metadata.tables["service_events"],
                    {
                        "id": event_id,
                        "service_id": ids["services"][0],
                        "event_type": "HEALTH_CHANGED",
                        "previous_state": "HEALTHY" if index == 0 else "UNHEALTHY",
                        "new_state": "UNHEALTHY" if index == 0 else "HEALTHY",
                        "occurred_at": now + timedelta(seconds=index),
                        "source": "HTTP",
                    },
                    index,
                )

        with engine.connect() as connection:
            table_names = list(ids)
            columns = {
                name: [column.name for column in metadata.tables[name].columns]
                for name in table_names
                if name != "host_metric_aggregates"
            }
            columns["host_metric_aggregates"] = [
                column.name
                for column in metadata.tables["host_metric_aggregates"].columns
            ]
            old_rows = snapshot(connection, columns, ids)
            old_counts = {
                name: connection.execute(
                    select(func.count()).select_from(metadata.tables[name])
                ).scalar_one()
                for name in table_names
            }
        engine.dispose()

        command.upgrade(config, "head")
        engine = create_engine(database_url, connect_args={"check_same_thread": False})
        with engine.connect() as connection:
            new_rows = snapshot(connection, columns, ids)
            new_counts = {
                name: connection.execute(
                    select(func.count()).select_from(metadata.tables[name])
                ).scalar_one()
                for name in table_names
            }
        if old_rows != new_rows or old_counts != new_counts:
            changed = {
                name: {"before": old_rows[name], "after": new_rows[name]}
                for name in old_rows
                if old_rows[name] != new_rows[name]
            }
            raise AssertionError(
                f"Phase 6 migration preservation mismatch: counts={old_counts!r}/"
                f"{new_counts!r}; changed={changed!r}"
            )
        engine.dispose()

        settings = Settings(
            _env_file=None,
            environment="test",
            database_url=database_url,
            collection_mode="MOCK",
            metrics_enabled=False,
            recovery_executor_mode="DISABLED",
            session_cookie_secure=False,
        )
        app = create_app(settings, initialize_schema=False)
        try:
            with TestClient(app) as client:
                login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "phase6e-migration-admin", "password": password},
                    headers={"Origin": "http://testserver"},
                )
                if login.status_code != 200:
                    raise AssertionError(
                        "isolated migrated database login returned "
                        f"{login.status_code}"
                    )
                services = client.get("/api/v1/services?limit=20&offset=0")
                incidents = client.get(
                    "/api/v1/incidents?target_id=phase6e-disabled-service&limit=20"
                )
                if services.status_code != 200 or incidents.status_code != 200:
                    raise AssertionError("existing migrated API reads failed")
                if services.json()["items"][0]["id"] != ids["services"][0]:
                    raise AssertionError("migrated service identifier did not survive API read")
                if {item["status"] for item in incidents.json()["items"]} != {
                    "OPEN",
                    "ACKNOWLEDGED",
                    "RESOLVED",
                }:
                    raise AssertionError("migrated incident states did not survive API read")
        finally:
            password = ""
            app.state.engine.dispose()

        output = ROOT / "artifacts/verification/phase6/integration"
        output.mkdir(parents=True, exist_ok=True)
        evidence = {
            "from_revision": PHASE_5_REVISION,
            "to_revision": "7e6c2f91b4a0",
            "database": "temporary isolated SQLite; not an operational database",
            "table_counts_before": old_counts,
            "table_counts_after": new_counts,
            "preserved_row_values": True,
            "preserved_references": True,
            "api_reads": {"services_status": 200, "incidents_status": 200},
            "incident_states": ["OPEN", "ACKNOWLEDGED", "RESOLVED"],
            "fixture_identifiers_only": True,
        }
        (output / "phase6e-phase5-migration-preservation.json").write_text(
            json.dumps(evidence, indent=2) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
