"""Bind recovery actions to their dependency graph at approval time.

Revision ID: 4d821f6ac930
Revises: 9a72c4d810ef
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "4d821f6ac930"
down_revision: str | None = "9a72c4d810ef"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "action_requests",
        sa.Column(
            "dependency_fingerprint",
            sa.String(64),
            nullable=False,
            server_default="4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945",
        ),
    )


def downgrade() -> None:
    op.drop_column("action_requests", "dependency_fingerprint")
