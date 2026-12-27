"""Golfers can suggest an option while voting is open; an organizer approves it (DEC-001, BR-05).

Revision ID: d4b9f6c32e58
Revises: c3a8e5b21d47
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d4b9f6c32e58"
down_revision = "c3a8e5b21d47"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "option_suggestions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("decision_id", sa.Uuid(), sa.ForeignKey("decisions.id", ondelete="RESTRICT"), nullable=False, index=True),
        sa.Column("suggested_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("reason", sa.Text()),
        sa.Column("option_id", sa.Uuid(), sa.ForeignKey("decision_options.id", ondelete="RESTRICT")),
        sa.Column("decided_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("decided_at", sa.DateTime(timezone=True)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.clock_timestamp()),
        sa.CheckConstraint("status IN ('pending','approved','declined')", name="ck_option_suggestions_status"),
    )


def downgrade() -> None:
    op.drop_table("option_suggestions")
