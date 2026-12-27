"""Shared participant lookups used by every trip module."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.api import denied
from app.modules.authorization.permissions import Permission
from app.modules.identity.models import User
from app.modules.trips.authorization import is_trip_permission_allowed
from app.modules.trips.models import Trip, TripParticipant


def lock_trip(db: Session, trip_id: UUID) -> None:
    """Creations that must not repeat queue behind each other, so two quick clicks cannot both pass the check."""
    db.execute(select(Trip.id).where(Trip.id == trip_id).with_for_update())


def same_text(column, value: str):
    return func.lower(func.trim(column)) == value.strip().lower()


def can(participant: TripParticipant, permission: Permission) -> bool:
    return is_trip_permission_allowed(participant.role, permission)


def display_name(user: User) -> str:
    return f"{user.first_name} {user.last_name}".strip()


def active_people(db: Session, trip_id: UUID) -> list[tuple[TripParticipant, User]]:
    rows = db.execute(
        select(TripParticipant, User).join(User, User.id == TripParticipant.user_id)
        .where(TripParticipant.trip_id == trip_id, TripParticipant.is_active.is_(True), User.is_active.is_(True))
        .order_by(TripParticipant.joined_at, TripParticipant.id)
    )
    return [(participant, user) for participant, user in rows]


def with_permission(db: Session, trip_id: UUID, permission: Permission) -> list[UUID]:
    return [u.id for p, u in active_people(db, trip_id) if can(p, permission)]


def names_by_participant(db: Session, trip_id: UUID) -> dict[UUID, str]:
    """Includes inactive participants, so history stays readable."""
    rows = db.execute(select(TripParticipant.id, User).join(User, User.id == TripParticipant.user_id)
                      .where(TripParticipant.trip_id == trip_id))
    return {participant_id: display_name(user) for participant_id, user in rows}


def participant_of(db: Session, trip_id: UUID, participant_id: UUID) -> TripParticipant:
    participant = db.scalar(select(TripParticipant).where(
        TripParticipant.id == participant_id, TripParticipant.trip_id == trip_id,
        TripParticipant.is_active.is_(True)))
    if participant is None:
        raise denied()
    return participant
