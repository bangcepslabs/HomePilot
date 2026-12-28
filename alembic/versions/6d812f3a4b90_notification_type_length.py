"""Allow recovery verification notification types."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "6d812f3a4b90"
down_revision: str | None = "5c732a1d9f20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite does not enforce VARCHAR lengths. Rebuilding this parent table with
    # batch_alter_table cascades into notification_deliveries and deletes rows.
    if op.get_bind().dialect.name == "sqlite":
        return
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.alter_column(
            "notification_type",
            existing_type=sa.String(length=24),
            type_=sa.String(length=48),
            existing_nullable=False,
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        return
    with op.batch_alter_table("notifications") as batch_op:
        batch_op.alter_column(
            "notification_type",
            existing_type=sa.String(length=48),
            type_=sa.String(length=24),
            existing_nullable=False,
        )
