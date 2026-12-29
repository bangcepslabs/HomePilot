"""Persist Host Agent disk and load metrics with replay keys."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9c4b6a1d2e80"
down_revision: str | None = "1c8d4e7a6b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("host_metrics", sa.Column("cpu_load_average", sa.JSON(), nullable=True))
    op.add_column("host_metrics", sa.Column("disk_read_bytes", sa.Integer(), nullable=True))
    op.add_column("host_metrics", sa.Column("disk_write_bytes", sa.Integer(), nullable=True))
    op.add_column("host_metrics", sa.Column("agent_id", sa.String(128), nullable=True))
    op.add_column("host_metrics", sa.Column("agent_version", sa.String(64), nullable=True))
    op.add_column("host_metrics", sa.Column("agent_sequence", sa.Integer(), nullable=True))
    op.create_index(
        "uq_host_metrics_agent_sequence",
        "host_metrics",
        ["agent_id", "agent_sequence"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_host_metrics_agent_sequence", table_name="host_metrics")
    for column in (
        "agent_sequence",
        "agent_version",
        "agent_id",
        "disk_write_bytes",
        "disk_read_bytes",
        "cpu_load_average",
    ):
        op.drop_column("host_metrics", column)
