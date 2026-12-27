"""Votes and constraints become tamper resistant (audit).

A vote row may only stop being the current one; a constraint may only gain its resolution.
Nothing existing is changed.

Revision ID: c3a8e5b21d47
Revises: b2d7f1a94c33
"""

from alembic import op

revision = "c3a8e5b21d47"
down_revision = "b2d7f1a94c33"
branch_labels = None
depends_on = None

ALLOWED = {"vote_responses": "ARRAY['is_current']", "vote_constraints": "ARRAY['resolution','resolved_by','resolved_at']"}


def upgrade() -> None:
    op.execute("""CREATE FUNCTION reject_rewrite() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'UPDATE' AND to_jsonb(NEW) - TG_ARGV::text[] = to_jsonb(OLD) - TG_ARGV::text[] THEN
                RETURN NEW;
            END IF;
            RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
        END $$""")
    for table, columns in ALLOWED.items():
        arguments = ", ".join(c for c in columns[6:-1].split(","))
        op.execute(f"CREATE TRIGGER {table}_append_only BEFORE UPDATE OR DELETE ON {table} "
                   f"FOR EACH ROW EXECUTE FUNCTION reject_rewrite({arguments})")
        op.execute(f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table} "
                   "FOR EACH STATEMENT EXECUTE FUNCTION reject_truncate()")


def downgrade() -> None:
    for table in ALLOWED:
        op.execute(f"DROP TRIGGER {table}_no_truncate ON {table}")
        op.execute(f"DROP TRIGGER {table}_append_only ON {table}")
    op.execute("DROP FUNCTION reject_rewrite()")
