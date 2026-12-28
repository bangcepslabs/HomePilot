"""Persist post-action observation verification progress."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "5c732a1d9f20"
down_revision: str | None = "31a6b8e9c442"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("service_observations") as batch_op:
        batch_op.add_column(sa.Column("collection_started_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("target_snapshot", sa.String(length=64)))
        batch_op.create_index(
            "ix_service_observations_verification",
            ["service_id", "collection_started_at", "observed_at"],
        )
    with op.batch_alter_table("action_requests") as batch_op:
        batch_op.add_column(sa.Column("execution_result", sa.String(length=24)))
        batch_op.add_column(sa.Column("verification_started_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("verification_deadline_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("verification_completed_at", sa.DateTime(timezone=True)))
        batch_op.add_column(sa.Column("verification_last_observation_id", sa.String(length=36)))
        batch_op.add_column(sa.Column("verification_last_observed_at", sa.DateTime(timezone=True)))
        batch_op.add_column(
            sa.Column(
                "verification_consecutive_successes",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(sa.Column("verification_reason", sa.String(length=64)))


def downgrade() -> None:
    with op.batch_alter_table("action_requests") as batch_op:
        batch_op.drop_column("verification_reason")
        batch_op.drop_column("verification_consecutive_successes")
        batch_op.drop_column("verification_completed_at")
        batch_op.drop_column("verification_last_observed_at")
        batch_op.drop_column("verification_last_observation_id")
        batch_op.drop_column("verification_deadline_at")
        batch_op.drop_column("verification_started_at")
        batch_op.drop_column("execution_result")
    with op.batch_alter_table("service_observations") as batch_op:
        batch_op.drop_index("ix_service_observations_verification")
        batch_op.drop_column("target_snapshot")
        batch_op.drop_column("collection_started_at")
