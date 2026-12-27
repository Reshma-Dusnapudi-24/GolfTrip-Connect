from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Numeric,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.modules.trips.enums import (
    TripStatus,
    TripRole,
    RSVPStatus,
)


RSVP_VALUES = (
    "'invited', 'viewed', 'interested', "
    "'confirmed', 'declined', 'waitlisted'"
)


class Trip(Base):
    __tablename__ = "trips"

    __table_args__ = (
        CheckConstraint(
            "length(trim(name)) > 0",
            name="ck_trips_name_not_empty",
        ),
        CheckConstraint(
            "end_date IS NULL OR start_date IS NULL "
            "OR end_date >= start_date",
            name="ck_trips_valid_dates",
        ),
        CheckConstraint(
            "status IN ('draft', 'planning', "
            "'confirmed', 'in_progress', "
            "'completed', 'closed', 'cancelled')",
            name="ck_trips_valid_status",
        ),
        CheckConstraint(
            "length(currency) = 3 "
            "AND currency = upper(currency)",
            name="ck_trips_valid_currency",
        ),
        CheckConstraint(
            "capacity IS NULL OR capacity > 0",
            name="ck_trips_valid_capacity",
        ),
        Index(
            "ix_trips_group_active",
            "group_id",
            "is_active",
        ),
        Index("ix_trips_status", "status"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    group_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("groups.id", ondelete="RESTRICT"),
        nullable=False,
    )

    created_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False,
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    destination: Mapped[str | None] = mapped_column(
        String(250),
        nullable=True,
    )

    start_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    end_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    capacity: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="USD",
        server_default="USD",
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(30),
        default=TripStatus.DRAFT.value,
        server_default=TripStatus.DRAFT.value,
        nullable=False,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    budget_per_person: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    trip_character: Mapped[str | None] = mapped_column(String(200))
    proposed_origins: Mapped[str | None] = mapped_column(String(300))
    copied_from_trip_id: Mapped[UUID | None] = mapped_column(ForeignKey("trips.id", ondelete="SET NULL"))

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TripParticipant(Base):
    __tablename__ = "trip_participants"

    __table_args__ = (
        UniqueConstraint(
            "trip_id",
            "user_id",
            name="uq_trip_participants_trip_user",
        ),
        CheckConstraint(
            "role IN ('organizer', 'co_organizer', "
            "'financial_coordinator', 'captain', "
            "'player', 'guest', 'spectator')",
            name="ck_trip_participants_valid_role",
        ),
        CheckConstraint(
            f"rsvp_status IN ({RSVP_VALUES})",
            name="ck_trip_participants_valid_rsvp",
        ),
        Index(
            "ix_trip_participants_user_active",
            "user_id",
            "is_active",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    trip_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("trips.id", ondelete="RESTRICT"),
        nullable=False,
    )

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    role: Mapped[str] = mapped_column(
        String(30),
        default=TripRole.PLAYER.value,
        server_default=TripRole.PLAYER.value,
        nullable=False,
    )

    rsvp_status: Mapped[str] = mapped_column(
        String(30),
        default=RSVPStatus.INVITED.value,
        server_default=RSVPStatus.INVITED.value,
        nullable=False,
    )

    # Where this golfer expects to travel from.
    origin: Mapped[str | None] = mapped_column(String(120))

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class TripInvitation(Base):
    __tablename__ = "trip_invitations"

    __table_args__ = (
        UniqueConstraint(
            "token_hash",
            name="uq_trip_invitations_token_hash",
        ),
        CheckConstraint(
            "expires_at > created_at",
            name="ck_trip_invitations_valid_expiry",
        ),
        CheckConstraint(
            "role IN ('player', 'guest', 'spectator')",
            name="ck_trip_invitations_valid_role",
        ),
        Index(
            "ix_trip_invitations_trip",
            "trip_id",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    trip_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("trips.id", ondelete="RESTRICT"),
        nullable=False,
    )

    invited_by: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    invited_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    invited_email: Mapped[str | None] = mapped_column(
        String(320),
        nullable=True,
    )

    role: Mapped[str] = mapped_column(
        String(30),
        default=TripRole.PLAYER.value,
        server_default=TripRole.PLAYER.value,
        nullable=False,
    )

    token_hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )

    viewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    redeemed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    redeemed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class TripRSVPHistory(Base):
    __tablename__ = "trip_rsvp_history"

    __table_args__ = (
        CheckConstraint(
            f"previous_status IS NULL OR "
            f"previous_status IN ({RSVP_VALUES})",
            name="ck_trip_rsvp_history_previous",
        ),
        CheckConstraint(
            f"new_status IN ({RSVP_VALUES})",
            name="ck_trip_rsvp_history_new",
        ),
        Index(
            "ix_trip_rsvp_history_participant",
            "participant_id",
            "created_at",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )

    participant_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "trip_participants.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    changed_by: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=True,
    )

    previous_status: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
    )

    new_status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
    )

    reason: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
