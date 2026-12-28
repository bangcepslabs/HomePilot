"""Add a database-backed AI worker lease for cross-process serialization."""

import sqlalchemy as sa

from alembic import op

revision = "1c8d4e7a6b20"
down_revision = "8b2f6d1a9c40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_worker_leases",
        sa.Column("id", sa.String(length=32), primary_key=True),
        sa.Column("owner_token", sa.String(length=36), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("ai_worker_leases")
