"""add run leases and questions

Revision ID: 3c1f0a7d92be
Revises: d8273f80fb56
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "3c1f0a7d92be"
down_revision = "d8273f80fb56"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("runs", sa.Column("lease_id", sa.Uuid(), nullable=True))
    op.add_column("runs", sa.Column("heartbeat_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("runs", sa.Column("attempts", sa.Integer(), server_default="0", nullable=False))
    op.add_column(
        "runs", sa.Column("questions", postgresql.JSONB(none_as_null=True), nullable=True)
    )
    op.add_column("runs", sa.Column("answers", postgresql.JSONB(none_as_null=True), nullable=True))
    # Alembic doesn't notice changes to check constraints, so this part is written by hand.
    op.drop_constraint(op.f("ck_runs_status"), "runs")
    op.create_check_constraint(
        op.f("ck_runs_status"),
        "runs",
        "status IN ('queued', 'running', 'awaiting_input', 'completed', 'failed', 'cancelled')",
    )


def downgrade() -> None:
    # The old version doesn't know these statuses.
    op.execute(
        "UPDATE runs SET status = 'failed', error_code = 'CANCELLED', "
        "error_message = 'This run was stopped.' WHERE status IN ('awaiting_input', 'cancelled')"
    )
    op.drop_constraint(op.f("ck_runs_status"), "runs")
    op.create_check_constraint(
        op.f("ck_runs_status"), "runs", "status IN ('queued', 'running', 'completed', 'failed')"
    )
    op.drop_column("runs", "answers")
    op.drop_column("runs", "questions")
    op.drop_column("runs", "attempts")
    op.drop_column("runs", "heartbeat_at")
    op.drop_column("runs", "lease_id")
