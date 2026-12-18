"""phase 2 service registry and observations

Revision ID: c71e6d9a32b1
Revises: bd5b67a67b7f
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "c71e6d9a32b1"
down_revision: str | None = "bd5b67a67b7f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "services",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("service_type", sa.String(24), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column("host_id", sa.String(128), nullable=False),
        sa.Column("adapter_type", sa.String(32), nullable=False),
        sa.Column("target_url", sa.String(2048)),
        sa.Column("check_interval_seconds", sa.Integer(), nullable=False),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False),
        sa.Column("failure_threshold", sa.Integer(), nullable=False),
        sa.Column("recovery_threshold", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("registered_at", sa.DateTime(), nullable=False),
        sa.Column("modified_at", sa.DateTime(), nullable=False),
        sa.Column("last_observed_at", sa.DateTime()),
    )
    op.create_index("ix_services_enabled_type", "services", ["enabled", "service_type"])
    op.create_table(
        "service_observations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "service_id",
            sa.String(64),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("observed_at", sa.DateTime(), nullable=False),
        sa.Column("execution_state", sa.String(24), nullable=False),
        sa.Column("health_state", sa.String(24), nullable=False),
        sa.Column("task_state", sa.String(24), nullable=False),
        sa.Column("task_name", sa.String(120)),
        sa.Column("task_started_at", sa.DateTime()),
        sa.Column("task_completed_at", sa.DateTime()),
        sa.Column("error_type", sa.String(64)),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("quality", sa.String(24), nullable=False),
        sa.Column("http_status", sa.Integer()),
        sa.Column("response_ms", sa.Float()),
        sa.Column("consecutive_successes", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("last_success_at", sa.DateTime()),
        sa.Column("last_failure_at", sa.DateTime()),
    )
    op.create_index(
        "ix_service_observations_service_time",
        "service_observations",
        ["service_id", "observed_at"],
    )
    op.create_table(
        "health_check_history",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "service_id",
            sa.String(64),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("result", sa.String(24), nullable=False),
        sa.Column("http_status", sa.Integer()),
        sa.Column("response_ms", sa.Float()),
        sa.Column("error_type", sa.String(64)),
        sa.Column("consecutive_successes", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
    )
    op.create_index(
        "ix_health_history_service_time", "health_check_history", ["service_id", "checked_at"]
    )
    op.create_table(
        "service_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("service_id", sa.String(64), sa.ForeignKey("services.id", ondelete="CASCADE")),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("previous_state", sa.String(24)),
        sa.Column("new_state", sa.String(24)),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("error_type", sa.String(64)),
    )
    op.create_index("ix_service_events_time", "service_events", ["occurred_at"])
    op.create_index(
        "ix_service_events_service_time", "service_events", ["service_id", "occurred_at"]
    )
    op.create_table(
        "container_metrics",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("container_id", sa.String(128), nullable=False),
        sa.Column("container_name", sa.String(255), nullable=False),
        sa.Column("measured_at", sa.DateTime(), nullable=False),
        sa.Column("cpu_percent", sa.Float()),
        sa.Column("memory_usage_bytes", sa.Integer()),
        sa.Column("memory_limit_bytes", sa.Integer()),
        sa.Column("network_rx_bytes", sa.Integer()),
        sa.Column("network_tx_bytes", sa.Integer()),
        sa.Column("block_read_bytes", sa.Integer()),
        sa.Column("block_write_bytes", sa.Integer()),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("quality", sa.String(24), nullable=False),
    )
    op.create_index(
        "ix_container_metrics_container_time", "container_metrics", ["container_id", "measured_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_container_metrics_container_time", table_name="container_metrics")
    op.drop_table("container_metrics")
    op.drop_index("ix_service_events_time", table_name="service_events")
    op.drop_index("ix_service_events_service_time", table_name="service_events")
    op.drop_table("service_events")
    op.drop_index("ix_health_history_service_time", table_name="health_check_history")
    op.drop_table("health_check_history")
    op.drop_index("ix_service_observations_service_time", table_name="service_observations")
    op.drop_table("service_observations")
    op.drop_index("ix_services_enabled_type", table_name="services")
    op.drop_table("services")
