"""Persist recovery worker ownership for lease fencing."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "31a6b8e9c442"
down_revision: str | None = "138d874eb9a8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("action_requests") as batch_op:
        batch_op.add_column(sa.Column("worker_id", sa.String(length=64), nullable=True))
        batch_op.create_index(
            "ix_action_requests_worker_lease",
            ["status", "lease_expires_at"],
        )


def downgrade() -> None:
    with op.batch_alter_table("action_requests") as batch_op:
        batch_op.drop_index("ix_action_requests_worker_lease")
        batch_op.drop_column("worker_id")
