from uuid import UUID

from sqlalchemy.orm import Session

from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission

from app.modules.notifications.service import notify
from app.modules.planning.service import release_assignments
from app.modules.trips.authorization import (
    access_denied,
    require_own_rsvp,
    require_trip_permission,
)

from app.modules.trips.enums import (
    RSVPStatus,
    TripRole,
    TripStatus,
)

from app.modules.trips.repository import TripRepository

from app.modules.trips.schemas import (
    TripRSVPUpdate,
    TripParticipantResponse,
    TripRSVPHistoryResponse,
)

from app.modules.trips.service import (
    conflict,
    require_active_parent_group,
)


RSVP_EDITABLE_STATUSES = frozenset({
    TripStatus.DRAFT.value,
    TripStatus.PLANNING.value,
})


SELF_SERVICE_STATUSES = frozenset({
    RSVPStatus.INTERESTED.value,
    RSVPStatus.CONFIRMED.value,
    RSVPStatus.DECLINED.value,
})


def require_rsvp_editable(trip):

    if trip.status not in RSVP_EDITABLE_STATUSES:
        raise conflict(
            "RSVP changes require a draft or planning trip"
        )


def validate_rsvp_request(
    current_status: str,
    requested_status: str,
):

    valid_statuses = {
        item.value for item in RSVPStatus
    }

    if current_status not in valid_statuses:
        raise conflict("Invalid current RSVP status")

    if requested_status not in SELF_SERVICE_STATUSES:
        raise conflict(
            "Requested RSVP status is not allowed"
        )


def resolve_rsvp_status(
    current_status: str,
    requested_status: str,
    role: str,
    capacity: int | None,
    confirmed_count: int,
) -> str:

    validate_rsvp_request(
        current_status,
        requested_status,
    )

    if requested_status != RSVPStatus.CONFIRMED.value:
        return requested_status

    if current_status == RSVPStatus.CONFIRMED.value:
        return RSVPStatus.CONFIRMED.value

    if role == TripRole.SPECTATOR.value:
        return RSVPStatus.CONFIRMED.value

    if capacity is None:
        return RSVPStatus.CONFIRMED.value

    if confirmed_count >= capacity:
        return RSVPStatus.WAITLISTED.value

    return RSVPStatus.CONFIRMED.value


def notify_waitlist(db: Session, repository: TripRepository, trip) -> None:
    """A place opened up: tell waitlisted golfers. They confirm it themselves."""
    waitlisted = [
        participant.user_id
        for participant in repository.list_participants(trip.id)
        if participant.rsvp_status == RSVPStatus.WAITLISTED.value
    ]
    notify(
        db, waitlisted, "waitlist_open", f"A place opened on {trip.name}",
        "Confirm your place before someone else does.",
        trip_id=trip.id, link=f"/trips/{trip.id}",
    )


def get_own_rsvp(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
) -> TripParticipantResponse:

    # Every role that can respond can also read its own participation, and the
    # client uses this record to decide which trip controls to show.
    trip, participant = require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_VIEW,
    )

    require_active_parent_group(
        db,
        trip.group_id,
    )

    return TripParticipantResponse.model_validate(
        participant
    )


def update_own_rsvp(
    db: Session,
    trip_id: UUID,
    data: TripRSVPUpdate,
    user_id: UUID,
) -> TripParticipantResponse:

    try:
        # Locks the trip before checking capacity.
        trip, participant = require_own_rsvp(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        require_rsvp_editable(trip)

        repository = TripRepository(db)

        previous_status = participant.rsvp_status

        confirmed_count = (
            repository.count_confirmed_participants(
                trip.id
            )
        )

        new_status = resolve_rsvp_status(
            current_status=previous_status,
            requested_status=data.status,
            role=participant.role,
            capacity=trip.capacity,
            confirmed_count=confirmed_count,
        )

        # Repeated requests do not create duplicate
        # RSVP history entries.
        if previous_status == new_status:

            response = (
                TripParticipantResponse.model_validate(
                    participant
                )
            )

            db.commit()

            return response

        repository.update_participant_rsvp(
            participant,
            new_status,
        )

        reason = data.reason

        if new_status == RSVPStatus.WAITLISTED.value:
            system_reason = "Trip capacity reached"

            reason = (
                f"{system_reason}; {reason}"
                if reason
                else system_reason
            )

        repository.create_rsvp_history(
            participant_id=participant.id,
            previous_status=previous_status,
            new_status=new_status,
            changed_by=user_id,
            reason=reason,
        )

        audit.record(
            db, user_id, "rsvp.changed", "participant", participant.id,
            trip_id=trip.id,
            data={"from": previous_status, "to": new_status},
        )
        if new_status == RSVPStatus.DECLINED.value:
            release_assignments(db, trip, participant, user_id)
        if previous_status == RSVPStatus.CONFIRMED.value:
            notify_waitlist(db, repository, trip)

        response = TripParticipantResponse.model_validate(
            participant
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def get_own_rsvp_history(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
) -> list[TripRSVPHistoryResponse]:

    trip, participant = require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_RSVP,
    )

    require_active_parent_group(
        db,
        trip.group_id,
    )

    repository = TripRepository(db)

    return [
        TripRSVPHistoryResponse.model_validate(item)
        for item in repository.list_rsvp_history(
            trip_id=trip_id,
            participant_id=participant.id,
        )
    ]


def get_trip_rsvp_summary(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
) -> dict:

    trip, actor = require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_MANAGE_PARTICIPANTS,
    )

    require_active_parent_group(
        db,
        trip.group_id,
    )

    repository = TripRepository(db)

    counts = repository.count_participants_by_rsvp(
        trip.id
    )

    confirmed_count = (
        repository.count_confirmed_participants(
            trip.id
        )
    )

    available_capacity = (
        None
        if trip.capacity is None
        else max(0, trip.capacity - confirmed_count)
    )

    return {
        "trip_id": str(trip.id),
        "capacity": trip.capacity,
        "confirmed_capacity_count": confirmed_count,
        "available_capacity": available_capacity,
        "is_full": (
            trip.capacity is not None
            and confirmed_count >= trip.capacity
        ),
        "total_active_participants": sum(
            counts.values()
        ),
        "rsvp_counts": counts,
    }
