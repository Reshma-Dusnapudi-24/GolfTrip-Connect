"""enhance trip invitations and rsvp

Revision ID: 6b9c3fc5eecd
Revises: 5a8a2eb4ddbc
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6b9c3fc5eecd"

down_revision: Union[str, Sequence[str], None] = (
    "5a8a2eb4ddbc"
)

branch_labels: Union[str, Sequence[str], None] = None

depends_on: Union[str, Sequence[str], None] = None


RSVP_VALUES = (
    "'invited', 'viewed', 'interested', "
    "'confirmed', 'declined', 'waitlisted'"
)


def upgrade() -> None:

    # Add trip capacity.

    op.add_column(
        "trips",
        sa.Column(
            "capacity",
            sa.Integer(),
            nullable=True,
        ),
    )

    op.create_check_constraint(
        "ck_trips_valid_capacity",
        "trips",
        "capacity IS NULL OR capacity > 0",
    )

    # Replace the old RSVP constraint.

    op.drop_constraint(
        "ck_trip_participants_valid_rsvp",
        "trip_participants",
        type_="check",
    )

    # Convert legacy RSVP values if records exist.

    op.execute(
        """
        UPDATE trip_participants
        SET rsvp_status = CASE
            WHEN rsvp_status = 'pending'
                THEN 'invited'
            WHEN rsvp_status = 'accepted'
                THEN 'confirmed'
            WHEN rsvp_status = 'tentative'
                THEN 'interested'
            ELSE rsvp_status
        END
        """
    )

    op.alter_column(
        "trip_participants",
        "rsvp_status",
        existing_type=sa.String(length=30),
        existing_nullable=False,
        server_default="invited",
    )

    op.create_check_constraint(
        "ck_trip_participants_valid_rsvp",
        "trip_participants",
        f"rsvp_status IN ({RSVP_VALUES})",
    )

    # Create scoped trip invitations.

    op.create_table(
        "trip_invitations",

        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "trip_id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "invited_by",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "invited_user_id",
            sa.Uuid(),
            nullable=True,
        ),

        sa.Column(
            "invited_email",
            sa.String(length=320),
            nullable=True,
        ),

        sa.Column(
            "role",
            sa.String(length=30),
            server_default="player",
            nullable=False,
        ),

        sa.Column(
            "token_hash",
            sa.String(length=64),
            nullable=False,
        ),

        sa.Column(
            "expires_at",
            sa.DateTime(timezone=True),
            nullable=False,
        ),

        sa.Column(
            "viewed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "redeemed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "redeemed_by",
            sa.Uuid(),
            nullable=True,
        ),

        sa.Column(
            "revoked_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.ForeignKeyConstraint(
            ["trip_id"],
            ["trips.id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["invited_user_id"],
            ["users.id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["redeemed_by"],
            ["users.id"],
            ondelete="RESTRICT",
        ),

        sa.UniqueConstraint(
            "token_hash",
            name="uq_trip_invitations_token_hash",
        ),

        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_trip_invitations_valid_expiry",
        ),

        sa.CheckConstraint(
            "role IN ('player', 'guest', 'spectator')",
            name="ck_trip_invitations_valid_role",
        ),
    )

    op.create_index(
        "ix_trip_invitations_trip",
        "trip_invitations",
        ["trip_id"],
        unique=False,
    )

    # Create RSVP transition history.

    op.create_table(
        "trip_rsvp_history",

        sa.Column(
            "id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "participant_id",
            sa.Uuid(),
            nullable=False,
        ),

        sa.Column(
            "changed_by",
            sa.Uuid(),
            nullable=True,
        ),

        sa.Column(
            "previous_status",
            sa.String(length=30),
            nullable=True,
        ),

        sa.Column(
            "new_status",
            sa.String(length=30),
            nullable=False,
        ),

        sa.Column(
            "reason",
            sa.Text(),
            nullable=True,
        ),

        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),

        sa.PrimaryKeyConstraint("id"),

        sa.ForeignKeyConstraint(
            ["participant_id"],
            ["trip_participants.id"],
            ondelete="RESTRICT",
        ),

        sa.ForeignKeyConstraint(
            ["changed_by"],
            ["users.id"],
            ondelete="RESTRICT",
        ),

        sa.CheckConstraint(
            f"previous_status IS NULL OR "
            f"previous_status IN ({RSVP_VALUES})",
            name="ck_trip_rsvp_history_previous",
        ),

        sa.CheckConstraint(
            f"new_status IN ({RSVP_VALUES})",
            name="ck_trip_rsvp_history_new",
        ),
    )

    op.create_index(
        "ix_trip_rsvp_history_participant",
        "trip_rsvp_history",
        ["participant_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:

    # Prevent destructive rollback after feature use.

    connection = op.get_bind()

    for table in (
        "trip_rsvp_history",
        "trip_invitations",
        "trip_participants",
    ):
        count = connection.execute(
            sa.text(f"SELECT COUNT(*) FROM {table}")
        ).scalar_one()

        if count > 0:
            raise RuntimeError(
                f"Unsafe downgrade: {table} contains records"
            )

    capacity_count = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM trips "
            "WHERE capacity IS NOT NULL"
        )
    ).scalar_one()

    if capacity_count > 0:
        raise RuntimeError(
            "Unsafe downgrade: trip capacity data exists"
        )

    op.drop_index(
        "ix_trip_rsvp_history_participant",
        table_name="trip_rsvp_history",
    )

    op.drop_table("trip_rsvp_history")

    op.drop_index(
        "ix_trip_invitations_trip",
        table_name="trip_invitations",
    )

    op.drop_table("trip_invitations")

    op.drop_constraint(
        "ck_trip_participants_valid_rsvp",
        "trip_participants",
        type_="check",
    )

    op.alter_column(
        "trip_participants",
        "rsvp_status",
        existing_type=sa.String(length=30),
        existing_nullable=False,
        server_default="pending",
    )

    op.create_check_constraint(
        "ck_trip_participants_valid_rsvp",
        "trip_participants",
        "rsvp_status IN "
        "('pending', 'accepted', 'declined', 'tentative')",
    )

    op.drop_constraint(
        "ck_trips_valid_capacity",
        "trips",
        type_="check",
    )

    op.drop_column("trips", "capacity")
