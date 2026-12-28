"""Persist automatic recovery evaluation and circuit breaker state."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "7e6c2f91b4a0"
down_revision: str | None = "6d812f3a4b90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("recovery_policies") as batch_op:
        batch_op.add_column(
            sa.Column(
                "automatic_dependencies_verified",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(sa.Column("circuit_open_reason", sa.String(length=64)))
        batch_op.add_column(sa.Column("circuit_incident_id", sa.String(length=36)))
        batch_op.add_column(sa.Column("circuit_action_id", sa.String(length=36)))
        batch_op.add_column(
            sa.Column("circuit_failure_count", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(sa.Column("circuit_last_result", sa.String(length=32)))
        batch_op.add_column(sa.Column("circuit_last_reset_at", sa.DateTime(timezone=True)))
        batch_op.add_column(
            sa.Column(
                "circuit_last_reset_admin_id",
                sa.String(length=36),
                sa.ForeignKey(
                    "admins.id",
                    name="fk_recovery_policy_reset_admin",
                    ondelete="SET NULL",
                ),
            )
        )
        batch_op.add_column(sa.Column("circuit_reset_reason", sa.String(length=500)))

    with op.batch_alter_table("action_requests") as batch_op:
        batch_op.alter_column(
            "request_admin_id",
            existing_type=sa.String(length=36),
            nullable=True,
            existing_nullable=False,
        )
        batch_op.add_column(
            sa.Column(
                "request_source", sa.String(length=24), nullable=False, server_default="MANUAL"
            )
        )
        batch_op.add_column(sa.Column("evaluation_observation_id", sa.String(length=36)))

    op.create_table(
        "recovery_policy_evaluations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "policy_id",
            sa.String(length=36),
            sa.ForeignKey("recovery_policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            sa.String(length=64),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("target_snapshot", sa.String(length=64), nullable=False),
        sa.Column("incident_id", sa.String(length=36)),
        sa.Column("last_observation_id", sa.String(length=36)),
        sa.Column("last_collection_started_at", sa.DateTime(timezone=True)),
        sa.Column("last_observed_at", sa.DateTime(timezone=True)),
        sa.Column("consecutive_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("first_failure_at", sa.DateTime(timezone=True)),
        sa.Column("last_evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_result", sa.String(length=24), nullable=False),
        sa.Column("last_reason", sa.String(length=64), nullable=False),
        sa.Column("incident_attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("hourly_attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("daily_attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_action_id", sa.String(length=36)),
        sa.Column("cooldown_until", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("policy_id", name="uq_recovery_policy_evaluation_policy"),
    )
    op.create_index(
        "ix_recovery_policy_evaluations_result_time",
        "recovery_policy_evaluations",
        ["last_result", "last_evaluated_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_recovery_policy_evaluations_result_time",
        table_name="recovery_policy_evaluations",
    )
    op.drop_table("recovery_policy_evaluations")
    with op.batch_alter_table("action_requests") as batch_op:
        batch_op.drop_column("evaluation_observation_id")
        batch_op.drop_column("request_source")
        batch_op.alter_column(
            "request_admin_id",
            existing_type=sa.String(length=36),
            nullable=False,
            existing_nullable=True,
        )
    with op.batch_alter_table("recovery_policies") as batch_op:
        batch_op.drop_column("circuit_reset_reason")
        batch_op.drop_column("circuit_last_reset_admin_id")
        batch_op.drop_column("circuit_last_reset_at")
        batch_op.drop_column("circuit_last_result")
        batch_op.drop_column("circuit_failure_count")
        batch_op.drop_column("circuit_action_id")
        batch_op.drop_column("circuit_incident_id")
        batch_op.drop_column("circuit_open_reason")
        batch_op.drop_column("automatic_dependencies_verified")
