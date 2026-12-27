"""Trip assumptions, group reuse, documents, notification settings and game definitions

Revision ID: a1c4e9d27b10
Revises: 7b21d0c94e3a
"""

import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a1c4e9d27b10"
down_revision = "7b21d0c94e3a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("trips", sa.Column("budget_per_person", sa.Numeric(12, 2)))
    op.add_column("trips", sa.Column("trip_character", sa.String(200)))
    op.add_column("trips", sa.Column("copied_from_trip_id", sa.Uuid()))
    op.create_foreign_key("fk_trips_copied_from", "trips", "trips", ["copied_from_trip_id"], ["id"], ondelete="SET NULL")
    op.add_column("trip_participants", sa.Column("origin", sa.String(120)))
    op.add_column("groups", sa.Column("house_rules", sa.Text()))
    stamp = sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("clock_timestamp()"), nullable=False)
    op.create_table(
        "trip_documents",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("trip_id", sa.Uuid(), sa.ForeignKey("trips.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("url", sa.String(500), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("added_by", sa.Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        stamp.copy())
    op.create_index("ix_trip_documents_trip_id", "trip_documents", ["trip_id"])
    op.create_index("ix_trip_documents_added_by", "trip_documents", ["added_by"])
    op.create_table(
        "notification_preferences",
        sa.Column("user_id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.Boolean(), nullable=False),
        sa.Column("muted", postgresql.JSONB(), nullable=False))
    definitions = op.create_table(
        "game_definition_versions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("rules", postgresql.JSONB(), nullable=False),
        sa.Column("common", sa.Text(), nullable=False),
        stamp.copy(),
        sa.UniqueConstraint("type", "version"))
    # Version 1 is copied here so later edits to the module can never rewrite history.
    from app.modules.games.definitions import COMMON, DEFINITIONS
    op.bulk_insert(definitions, [{"id": uuid.uuid4(), "type": key, "version": 1, "name": name, "rules": rules, "common": COMMON}
                                 for key, (name, rules) in DEFINITIONS.items()])
    op.execute("CREATE TRIGGER game_definition_versions_append_only BEFORE UPDATE OR DELETE ON game_definition_versions "
               "FOR EACH ROW EXECUTE FUNCTION reject_mutation()")
    op.execute("CREATE TRIGGER game_definition_versions_no_truncate BEFORE TRUNCATE ON game_definition_versions "
               "FOR EACH STATEMENT EXECUTE FUNCTION reject_truncate()")


def downgrade() -> None:
    op.drop_table("game_definition_versions")
    op.drop_table("notification_preferences")
    op.drop_table("trip_documents")
    op.drop_column("groups", "house_rules")
    op.drop_column("trip_participants", "origin")
    op.drop_constraint("fk_trips_copied_from", "trips", type_="foreignkey")
    op.drop_column("trips", "copied_from_trip_id")
    op.drop_column("trips", "trip_character")
    op.drop_column("trips", "budget_per_person")
