"""Persist alert rules, incidents, notifications, and delivery outbox.

Revision ID: f15a9c6e2d71
Revises: e83bf92a6d41
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "f15a9c6e2d71"
down_revision: str | None = "e83bf92a6d41"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "alert_rules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("rule_type", sa.String(32), nullable=False),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column("target_id", sa.String(128)),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("warning_threshold", sa.Float()),
        sa.Column("critical_threshold", sa.Float()),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("critical_duration_seconds", sa.Integer(), nullable=False),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False),
        sa.Column("recovery_successes", sa.Integer(), nullable=False),
        sa.Column("cooldown_seconds", sa.Integer(), nullable=False),
        sa.Column("channel_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_alert_rules_enabled_type", "alert_rules", ["enabled", "rule_type"])
    op.create_table(
        "alert_rule_states",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "rule_id",
            sa.String(36),
            sa.ForeignKey("alert_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_key", sa.String(128), nullable=False),
        sa.Column("condition_level", sa.String(16), nullable=False),
        sa.Column("breach_started_at", sa.DateTime()),
        sa.Column("consecutive_breaches", sa.Integer(), nullable=False),
        sa.Column("consecutive_recoveries", sa.Integer(), nullable=False),
        sa.Column("last_evaluated_at", sa.DateTime(), nullable=False),
        sa.Column("last_data_at", sa.DateTime()),
        sa.Column("last_notification_at", sa.DateTime()),
        sa.UniqueConstraint("rule_id", "target_key", name="uq_alert_rule_state_target"),
    )
    op.create_index("ix_alert_rule_states_evaluated", "alert_rule_states", ["last_evaluated_at"])
    op.create_table(
        "incidents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("rule_id", sa.String(36), sa.ForeignKey("alert_rules.id", ondelete="SET NULL")),
        sa.Column("rule_name", sa.String(120), nullable=False),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column("target_id", sa.String(128)),
        sa.Column("target_key", sa.String(128), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(), nullable=False),
        sa.Column("resolved_at", sa.DateTime()),
        sa.Column("observed_value", sa.Float()),
        sa.Column("cause", sa.String(500), nullable=False),
        sa.Column("acknowledgement_note", sa.String(500)),
        sa.Column("closure_reason", sa.String(32)),
    )
    op.create_index("ix_incidents_status_created", "incidents", ["status", "first_seen_at"])
    op.create_index("ix_incidents_target_status", "incidents", ["target_id", "status"])
    op.create_index(
        "uq_incidents_active_rule_target",
        "incidents",
        ["rule_id", "target_key"],
        unique=True,
        sqlite_where=sa.text("status != 'RESOLVED'"),
    )
    op.create_table(
        "notification_channels",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("channel_type", sa.String(16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="SET NULL")),
        sa.Column("notification_type", sa.String(24), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("read_at", sa.DateTime()),
    )
    op.create_index("ix_notifications_created", "notifications", ["created_at"])
    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "notification_id",
            sa.String(36),
            sa.ForeignKey("notifications.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "channel_id",
            sa.String(36),
            sa.ForeignKey("notification_channels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime()),
        sa.Column("last_error", sa.String(128)),
        sa.Column("sent_at", sa.DateTime()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "notification_id", "channel_id", name="uq_delivery_notification_channel"
        ),
    )
    op.create_index(
        "ix_notification_deliveries_status_due",
        "notification_deliveries",
        ["status", "next_attempt_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_deliveries_status_due", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
    op.drop_index("ix_notifications_created", table_name="notifications")
    op.drop_table("notifications")
    op.drop_table("notification_channels")
    op.drop_index("uq_incidents_active_rule_target", table_name="incidents")
    op.drop_index("ix_incidents_target_status", table_name="incidents")
    op.drop_index("ix_incidents_status_created", table_name="incidents")
    op.drop_table("incidents")
    op.drop_index("ix_alert_rule_states_evaluated", table_name="alert_rule_states")
    op.drop_table("alert_rule_states")
    op.drop_index("ix_alert_rules_enabled_type", table_name="alert_rules")
    op.drop_table("alert_rules")
