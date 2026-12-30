"""Persist service dependency edges for recovery safety.

Revision ID: 9a72c4d810ef
Revises: b271f0e9c82a
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "9a72c4d810ef"
down_revision: str | None = "b271f0e9c82a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "service_dependencies",
        sa.Column("service_id", sa.String(64), nullable=False),
        sa.Column("dependency_id", sa.String(64), nullable=False),
        sa.CheckConstraint("service_id <> dependency_id", name="ck_service_dependency_not_self"),
        sa.ForeignKeyConstraint(["dependency_id"], ["services.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["service_id"], ["services.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("service_id", "dependency_id"),
    )
    op.create_index("ix_service_dependencies_dependency", "service_dependencies", ["dependency_id"])


def downgrade() -> None:
    op.drop_index("ix_service_dependencies_dependency", table_name="service_dependencies")
    op.drop_table("service_dependencies")
