"""Add multi-resolution host metric aggregates.

Revision ID: e83bf92a6d41
Revises: c71e6d9a32b1
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e83bf92a6d41"
down_revision: str | None = "c71e6d9a32b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "host_metric_aggregates",
        sa.Column(
            "host_id",
            sa.String(128),
            sa.ForeignKey("hosts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("resolution", sa.String(8), primary_key=True),
        sa.Column("bucket_start", sa.DateTime(), primary_key=True),
        sa.Column("observed_samples", sa.Integer(), nullable=False),
        sa.Column("expected_samples", sa.Integer(), nullable=False),
        sa.Column("missing_samples", sa.Integer(), nullable=False),
        sa.Column("quality", sa.String(24), nullable=False),
        sa.Column("cpu_valid_samples", sa.Integer(), nullable=False),
        sa.Column("cpu_avg", sa.Float()),
        sa.Column("cpu_min", sa.Float()),
        sa.Column("cpu_max", sa.Float()),
        sa.Column("memory_valid_samples", sa.Integer(), nullable=False),
        sa.Column("memory_avg_bytes", sa.Float()),
        sa.Column("memory_min_bytes", sa.Integer()),
        sa.Column("memory_max_bytes", sa.Integer()),
        sa.Column("swap_valid_samples", sa.Integer(), nullable=False),
        sa.Column("swap_avg_bytes", sa.Float()),
        sa.Column("swap_min_bytes", sa.Integer()),
        sa.Column("swap_max_bytes", sa.Integer()),
        sa.Column("disk_valid_samples", sa.Integer(), nullable=False),
        sa.Column("disk_avg_bytes", sa.Float()),
        sa.Column("disk_min_bytes", sa.Integer()),
        sa.Column("disk_max_bytes", sa.Integer()),
        sa.Column("counter_valid_samples", sa.Integer(), nullable=False),
        sa.Column("counter_reset_count", sa.Integer(), nullable=False),
        sa.Column("network_sent_delta_bytes", sa.Integer()),
        sa.Column("network_received_delta_bytes", sa.Integer()),
    )
    op.create_index(
        "ix_host_metric_aggregates_query",
        "host_metric_aggregates",
        ["host_id", "resolution", "bucket_start"],
    )


def downgrade() -> None:
    op.drop_index("ix_host_metric_aggregates_query", table_name="host_metric_aggregates")
    op.drop_table("host_metric_aggregates")
