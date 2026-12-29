"""add trials

Revision ID: e56c355ffda8
Revises: 3c1f0a7d92be
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e56c355ffda8"
down_revision = "3c1f0a7d92be"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "trials",
        sa.Column("nct_id", sa.String(length=11), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("nct_id", name=op.f("pk_trials")),
    )


def downgrade() -> None:
    op.drop_table("trials")
