"""Persist statistical analysis runs, anomaly events, and trend snapshots."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "4a7c9d2e1f30"
down_revision: str | None = "7e6c2f91b4a0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("completed_at", sa.DateTime()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("algorithm_version", sa.String(32), nullable=False),
        sa.Column("baseline_hours", sa.Integer(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("anomaly_count", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(64)),
    )
    op.create_index("ix_analysis_runs_started", "analysis_runs", ["started_at"])
    op.create_table(
        "anomaly_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("dedupe_key", sa.String(256), nullable=False),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_id", sa.String(128), nullable=False),
        sa.Column("target_name", sa.String(120), nullable=False),
        sa.Column("metric", sa.String(48), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("scope", sa.String(64), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("algorithm", sa.String(32), nullable=False),
        sa.Column("algorithm_version", sa.String(32), nullable=False),
        sa.Column("baseline_hours", sa.Integer(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(), nullable=False),
        sa.Column("resolved_at", sa.DateTime()),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("baseline", sa.Float(), nullable=False),
        sa.Column("scale", sa.Float()),
        sa.Column("deviation_score", sa.Float()),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("window_start", sa.DateTime(), nullable=False),
        sa.Column("window_end", sa.DateTime(), nullable=False),
        sa.Column("quality", sa.String(24), nullable=False),
        sa.Column("related_observation_id", sa.String(36)),
        sa.Column("incident_id", sa.String(36)),
        sa.UniqueConstraint("dedupe_key", name="uq_anomaly_events_dedupe"),
    )
    op.create_index("ix_anomaly_events_state_time", "anomaly_events", ["state", "last_seen_at"])
    op.create_index(
        "ix_anomaly_events_target_metric", "anomaly_events", ["target_type", "target_id", "metric"]
    )
    op.create_table(
        "trend_estimates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("target_type", sa.String(24), nullable=False),
        sa.Column("target_id", sa.String(128), nullable=False),
        sa.Column("target_name", sa.String(120), nullable=False),
        sa.Column("metric", sa.String(48), nullable=False),
        sa.Column("source", sa.String(32), nullable=False),
        sa.Column("scope", sa.String(64), nullable=False),
        sa.Column("algorithm_version", sa.String(32), nullable=False),
        sa.Column("computed_at", sa.DateTime(), nullable=False),
        sa.Column("window_start", sa.DateTime(), nullable=False),
        sa.Column("window_end", sa.DateTime(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("current_value", sa.Float()),
        sa.Column("slope_per_hour", sa.Float()),
        sa.Column("threshold_value", sa.Float()),
        sa.Column("hours_to_threshold", sa.Float()),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("quality", sa.String(24), nullable=False),
        sa.UniqueConstraint(
            "target_type",
            "target_id",
            "metric",
            "source",
            "scope",
            name="uq_trend_estimate_target_metric_source_scope",
        ),
    )
    op.create_index(
        "ix_trend_estimates_target_metric_time",
        "trend_estimates",
        ["target_type", "target_id", "metric", "computed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_trend_estimates_target_metric_time", table_name="trend_estimates")
    op.drop_table("trend_estimates")
    op.drop_index("ix_anomaly_events_target_metric", table_name="anomaly_events")
    op.drop_index("ix_anomaly_events_state_time", table_name="anomaly_events")
    op.drop_table("anomaly_events")
    op.drop_index("ix_analysis_runs_started", table_name="analysis_runs")
    op.drop_table("analysis_runs")
