from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.trips.enums import (
    RSVPStatus,
    TripRole,
)

from app.modules.trips.models import (
    Trip,
    TripParticipant,
    TripInvitation,
    TripRSVPHistory,
)


class TripRepository:

    def __init__(self, db: Session):
        self.db = db

    # ------------------------------------------
    # TRIP OPERATIONS
    # ------------------------------------------

    def create_trip(self, **data) -> Trip:
        trip = Trip(**data)

        self.db.add(trip)
        self.db.flush()

        return trip

    def get_trip(
        self,
        trip_id: UUID,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> Trip | None:

        statement = select(Trip).where(
            Trip.id == trip_id
        )

        if not include_inactive:
            statement = statement.where(
                Trip.is_active.is_(True)
            )

        if for_update:
            statement = (
                statement
                .with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def list_group_trips(
        self,
        group_id: UUID,
        limit: int = 20,
        offset: int = 0,
        include_inactive: bool = False,
    ) -> tuple[list[Trip], int]:

        filters = [
            Trip.group_id == group_id
        ]

        if not include_inactive:
            filters.append(
                Trip.is_active.is_(True)
            )

        count_statement = (
            select(func.count())
            .select_from(Trip)
            .where(*filters)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        statement = (
            select(Trip)
            .where(*filters)
            .order_by(
                Trip.created_at.desc(),
                Trip.id,
            )
            .limit(limit)
            .offset(offset)
        )

        items = list(
            self.db.scalars(statement).all()
        )

        return items, total

    def list_user_trips(
        self,
        user_id: UUID,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Trip], int]:

        filters = [
            TripParticipant.user_id == user_id,
            TripParticipant.is_active.is_(True),
            Trip.is_active.is_(True),
        ]

        count_statement = (
            select(func.count())
            .select_from(Trip)
            .join(
                TripParticipant,
                TripParticipant.trip_id == Trip.id,
            )
            .where(*filters)
        )

        total = self.db.scalar(
            count_statement
        ) or 0

        statement = (
            select(Trip)
            .join(
                TripParticipant,
                TripParticipant.trip_id == Trip.id,
            )
            .where(*filters)
            .order_by(
                Trip.created_at.desc(),
                Trip.id,
            )
            .limit(limit)
            .offset(offset)
        )

        items = list(
            self.db.scalars(statement).all()
        )

        return items, total

    def update_trip(
        self,
        trip: Trip,
        **data,
    ) -> Trip:

        allowed_fields = {
            "name",
            "description",
            "destination",
            "start_date",
            "end_date",
            "capacity",
            "currency",
        }

        invalid_fields = set(data) - allowed_fields

        if invalid_fields:
            raise ValueError(
                f"Unsupported trip fields: {invalid_fields}"
            )

        for field, value in data.items():
            setattr(trip, field, value)

        self.db.flush()

        return trip

    def update_trip_status(
        self,
        trip: Trip,
        status: str,
    ) -> Trip:

        trip.status = status

        self.db.flush()

        return trip

    def deactivate_trip(
        self,
        trip: Trip,
    ) -> Trip:

        trip.is_active = False

        self.db.flush()

        return trip

    # ------------------------------------------
    # PARTICIPANT OPERATIONS
    # ------------------------------------------

    def create_participant(
        self,
        **data,
    ) -> TripParticipant:

        participant = TripParticipant(**data)

        self.db.add(participant)
        self.db.flush()

        return participant

    def get_participant(
        self,
        trip_id: UUID,
        user_id: UUID,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> TripParticipant | None:

        statement = select(TripParticipant).where(
            TripParticipant.trip_id == trip_id,
            TripParticipant.user_id == user_id,
        )

        if not include_inactive:
            statement = statement.where(
                TripParticipant.is_active.is_(True)
            )

        if for_update:
            statement = (
                statement
                .with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def get_participant_by_id(
        self,
        trip_id: UUID,
        participant_id: UUID,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> TripParticipant | None:

        statement = select(TripParticipant).where(
            TripParticipant.id == participant_id,
            TripParticipant.trip_id == trip_id,
        )

        if not include_inactive:
            statement = statement.where(
                TripParticipant.is_active.is_(True)
            )

        if for_update:
            statement = (
                statement
                .with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def list_participants(
        self,
        trip_id: UUID,
        include_inactive: bool = False,
    ) -> list[TripParticipant]:

        statement = select(TripParticipant).where(
            TripParticipant.trip_id == trip_id
        )

        if not include_inactive:
            statement = statement.where(
                TripParticipant.is_active.is_(True)
            )

        statement = statement.order_by(
            TripParticipant.joined_at,
            TripParticipant.id,
        )

        return list(
            self.db.scalars(statement).all()
        )

    def update_participant_role(
        self,
        participant: TripParticipant,
        role: str,
    ) -> TripParticipant:

        participant.role = role

        self.db.flush()

        return participant

    def update_participant_rsvp(
        self,
        participant: TripParticipant,
        status: str,
    ) -> TripParticipant:

        participant.rsvp_status = status

        self.db.flush()

        return participant

    def deactivate_participant(
        self,
        participant: TripParticipant,
    ) -> TripParticipant:

        participant.is_active = False

        self.db.flush()

        return participant

    def reactivate_participant(
        self,
        participant: TripParticipant,
    ) -> TripParticipant:

        participant.is_active = True

        self.db.flush()

        return participant

    # ------------------------------------------
    # PARTICIPANT COUNTS
    # ------------------------------------------

    def count_active_organizers(
        self,
        trip_id: UUID,
    ) -> int:

        statement = (
            select(func.count())
            .select_from(TripParticipant)
            .where(
                TripParticipant.trip_id == trip_id,
                TripParticipant.role == TripRole.ORGANIZER.value,
                TripParticipant.is_active.is_(True),
            )
        )

        return self.db.scalar(statement) or 0

    def count_confirmed_participants(
        self,
        trip_id: UUID,
    ) -> int:

        statement = (
            select(func.count())
            .select_from(TripParticipant)
            .where(
                TripParticipant.trip_id == trip_id,
                TripParticipant.is_active.is_(True),
                TripParticipant.rsvp_status
                == RSVPStatus.CONFIRMED.value,
                TripParticipant.role
                != TripRole.SPECTATOR.value,
            )
        )

        return self.db.scalar(statement) or 0

    def count_participants_by_rsvp(
        self,
        trip_id: UUID,
    ) -> dict[str, int]:

        statement = (
            select(
                TripParticipant.rsvp_status,
                func.count(),
            )
            .where(
                TripParticipant.trip_id == trip_id,
                TripParticipant.is_active.is_(True),
            )
            .group_by(
                TripParticipant.rsvp_status
            )
        )

        counts = {
            status.value: 0
            for status in RSVPStatus
        }

        for status, count in self.db.execute(statement):
            counts[status] = count

        return counts

    # ------------------------------------------
    # INVITATION OPERATIONS
    # ------------------------------------------

    def create_invitation(
        self,
        **data,
    ) -> TripInvitation:

        invitation = TripInvitation(**data)

        self.db.add(invitation)
        self.db.flush()

        return invitation

    def get_invitation_by_hash(
        self,
        token_hash: str,
        for_update: bool = False,
    ) -> TripInvitation | None:

        statement = select(TripInvitation).where(
            TripInvitation.token_hash == token_hash
        )

        if for_update:
            statement = (
                statement
                .with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def get_invitation_by_id(
        self,
        trip_id: UUID,
        invitation_id: UUID,
        for_update: bool = False,
    ) -> TripInvitation | None:

        statement = select(TripInvitation).where(
            TripInvitation.id == invitation_id,
            TripInvitation.trip_id == trip_id,
        )

        if for_update:
            statement = (
                statement
                .with_for_update()
                .execution_options(populate_existing=True)
            )

        return self.db.scalar(statement)

    def list_invitations(
        self,
        trip_id: UUID,
    ) -> list[TripInvitation]:

        statement = (
            select(TripInvitation)
            .where(
                TripInvitation.trip_id == trip_id
            )
            .order_by(
                TripInvitation.created_at.desc(),
                TripInvitation.id,
            )
        )

        return list(
            self.db.scalars(statement).all()
        )

    def update_invitation(
        self,
        invitation: TripInvitation,
        **data,
    ) -> TripInvitation:

        allowed_fields = {
            "viewed_at",
            "redeemed_at",
            "redeemed_by",
            "revoked_at",
        }

        invalid_fields = set(data) - allowed_fields

        if invalid_fields:
            raise ValueError(
                f"Unsupported invitation fields: {invalid_fields}"
            )

        for field, value in data.items():
            setattr(invitation, field, value)

        self.db.flush()

        return invitation

    # ------------------------------------------
    # RSVP HISTORY OPERATIONS
    # ------------------------------------------

    def create_rsvp_history(
        self,
        participant_id: UUID,
        previous_status: str | None,
        new_status: str,
        changed_by: UUID | None = None,
        reason: str | None = None,
    ) -> TripRSVPHistory:

        history = TripRSVPHistory(
            participant_id=participant_id,
            previous_status=previous_status,
            new_status=new_status,
            changed_by=changed_by,
            reason=reason,
        )

        self.db.add(history)
        self.db.flush()

        return history

    def list_rsvp_history(
        self,
        trip_id: UUID,
        participant_id: UUID,
    ) -> list[TripRSVPHistory]:

        statement = (
            select(TripRSVPHistory)
            .join(
                TripParticipant,
                TripParticipant.id
                == TripRSVPHistory.participant_id,
            )
            .where(
                TripRSVPHistory.participant_id
                == participant_id,
                TripParticipant.trip_id == trip_id,
            )
            .order_by(
                TripRSVPHistory.created_at,
                TripRSVPHistory.id,
            )
        )

        return list(
            self.db.scalars(statement).all()
        )
