"""Refuse TRUNCATE on append-only tables

Row triggers do not fire for TRUNCATE, so history could still be emptied in one statement.

Revision ID: 7b21d0c94e3a
Revises: 511fe148d1c6
"""

from alembic import op

revision = "7b21d0c94e3a"
down_revision = "511fe148d1c6"
branch_labels = None
depends_on = None

TABLES = (
    "audit_events", "commitment_entries", "course_versions", "decision_option_versions", "decision_records", "financial_reconciliations",
    "handicap_snapshots", "itinerary_changes", "obligation_entries", "obligation_transitions", "payment_allocations", "payment_records",
    "round_results", "ruleset_versions", "score_events", "vendor_payments",
)


def upgrade() -> None:
    op.execute("""CREATE FUNCTION reject_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$""")
    for table in TABLES:
        op.execute(f"CREATE TRIGGER {table}_no_truncate BEFORE TRUNCATE ON {table} FOR EACH STATEMENT EXECUTE FUNCTION reject_truncate()")


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP TRIGGER {table}_no_truncate ON {table}")
    op.execute("DROP FUNCTION reject_truncate()")
