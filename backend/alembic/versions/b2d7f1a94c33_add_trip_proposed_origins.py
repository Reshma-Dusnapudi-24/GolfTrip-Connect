"""Cities a group expects to travel from, proposed when a trip is set up (journey stage 1).

Revision ID: b2d7f1a94c33
Revises: a1c4e9d27b10
"""

from alembic import op
import sqlalchemy as sa

revision = "b2d7f1a94c33"
down_revision = "a1c4e9d27b10"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("proposed_origins", sa.String(300), nullable=True))


def downgrade() -> None:
    op.drop_column("trips", "proposed_origins")
