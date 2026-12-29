"""Persist normalized service adapter observations."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b271f0e9c82a"
down_revision: str | None = "9c4b6a1d2e80"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "service_observations", sa.Column("adapter_version", sa.String(32), nullable=True)
    )
    op.add_column(
        "service_observations",
        sa.Column("connection_state", sa.String(24), nullable=False, server_default="UNKNOWN"),
    )
    op.add_column(
        "service_observations",
        sa.Column("database_state", sa.String(24), nullable=False, server_default="UNKNOWN"),
    )
    op.add_column(
        "service_observations", sa.Column("service_version", sa.String(128), nullable=True)
    )
    op.add_column("service_observations", sa.Column("uptime_seconds", sa.Float(), nullable=True))
    op.add_column(
        "service_observations",
        sa.Column("capabilities", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "service_observations", sa.Column("unresolved_event_count", sa.Integer(), nullable=True)
    )
    op.add_column(
        "service_observations", sa.Column("last_job_success_at", sa.DateTime(), nullable=True)
    )
    op.add_column(
        "service_observations", sa.Column("last_job_failure_at", sa.DateTime(), nullable=True)
    )
def downgrade() -> None:
    for column in (
        "last_job_failure_at",
        "last_job_success_at",
        "unresolved_event_count",
        "capabilities",
        "uptime_seconds",
        "service_version",
        "database_state",
        "connection_state",
        "adapter_version",
    ):
        op.drop_column("service_observations", column)
