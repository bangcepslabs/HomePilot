"""Add isolated AI analysis jobs and reports."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8b2f6d1a9c40"
down_revision: str | None = "4a7c9d2e1f30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_analysis_jobs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("analysis_type", sa.String(32), nullable=False),
        sa.Column("target_key", sa.String(128), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("request_fingerprint", sa.String(64), nullable=False),
        sa.Column("period_start", sa.DateTime(), nullable=False),
        sa.Column("period_end", sa.DateTime(), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("result_json", sa.JSON()),
        sa.Column("error_code", sa.String(48)),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("started_at", sa.DateTime()),
        sa.Column("completed_at", sa.DateTime()),
        sa.UniqueConstraint("request_fingerprint", name="uq_ai_analysis_job_fingerprint"),
    )
    op.create_index(
        "ix_ai_analysis_jobs_status_created", "ai_analysis_jobs", ["status", "created_at"]
    )
    op.create_index(
        "ix_ai_analysis_jobs_target_type_period",
        "ai_analysis_jobs",
        ["target_key", "analysis_type", "period_start", "period_end"],
    )
    op.create_table(
        "ai_analysis_reports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "job_id",
            sa.String(36),
            sa.ForeignKey("ai_analysis_jobs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("analysis_type", sa.String(32), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("period_start", sa.DateTime(), nullable=False),
        sa.Column("period_end", sa.DateTime(), nullable=False),
        sa.Column("content_json", sa.JSON(), nullable=False),
        sa.Column("generated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint(
            "analysis_type", "period_start", "period_end", name="uq_ai_report_period"
        ),
    )
    op.create_index("ix_ai_reports_generated", "ai_analysis_reports", ["generated_at"])
    op.create_table(
        "ai_provider_settings",
        sa.Column("id", sa.String(24), primary_key=True),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("automatic_enabled", sa.Boolean(), nullable=False),
        sa.Column("daily_reports_enabled", sa.Boolean(), nullable=False),
        sa.Column("daily_report_time", sa.String(5), nullable=False),
        sa.Column("weekly_reports_enabled", sa.Boolean(), nullable=False),
        sa.Column("weekly_report_weekday", sa.Integer(), nullable=False),
        sa.Column("weekly_report_time", sa.String(5), nullable=False),
        sa.Column("report_retention_days", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "ai_usage_records",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "job_id",
            sa.String(36),
            sa.ForeignKey("ai_analysis_jobs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("provider", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_ai_usage_created_provider", "ai_usage_records", ["created_at", "provider"])


def downgrade() -> None:
    op.drop_index("ix_ai_usage_created_provider", table_name="ai_usage_records")
    op.drop_table("ai_usage_records")
    op.drop_table("ai_provider_settings")
    op.drop_index("ix_ai_reports_generated", table_name="ai_analysis_reports")
    op.drop_table("ai_analysis_reports")
    op.drop_index("ix_ai_analysis_jobs_target_type_period", table_name="ai_analysis_jobs")
    op.drop_index("ix_ai_analysis_jobs_status_created", table_name="ai_analysis_jobs")
    op.drop_table("ai_analysis_jobs")
