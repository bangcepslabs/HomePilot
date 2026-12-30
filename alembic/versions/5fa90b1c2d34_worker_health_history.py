"""Persist bounded worker health samples.

Revision ID: 5fa90b1c2d34
Revises: 4d821f6ac930
"""

import sqlalchemy as sa

from alembic import op

revision = "5fa90b1c2d34"
down_revision = "4d821f6ac930"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "worker_health_samples",
        sa.Column("worker_name", sa.String(length=64), nullable=False),
        sa.Column("sampled_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("heartbeat_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("worker_name", "sampled_at"),
    )
    op.create_index(
        "ix_worker_health_samples_sampled_at",
        "worker_health_samples",
        ["sampled_at"],
        unique=False,
    )
    op.create_index(
        "ix_worker_health_samples_worker_sampled",
        "worker_health_samples",
        ["worker_name", "sampled_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_worker_health_samples_worker_sampled", table_name="worker_health_samples")
    op.drop_index("ix_worker_health_samples_sampled_at", table_name="worker_health_samples")
    op.drop_table("worker_health_samples")
