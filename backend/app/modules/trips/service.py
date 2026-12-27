from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.trips.models import Trip
from app.modules.groups.models import Group
from app.modules.audit import service as audit
from app.modules.golf.models import GolfRound
from app.modules.authorization.permissions import Permission

from app.modules.finance.models import TripCostCommitment
from app.modules.groups import repository as group_repository

from app.modules.trips.authorization import (
    access_denied,
    require_active_user,
    require_trip_creation_permission,
    require_trip_view,
    require_trip_update,
    require_trip_close,
    is_trip_permission_allowed,
)

from app.modules.trips.enums import (
    TripStatus,
    TripRole,
    RSVPStatus,
)

from app.modules.trips.models import (
    Trip,
    TripParticipant,
)

from app.modules.trips.repository import TripRepository

from app.modules.trips.schemas import (
    TripCreate,
    TripUpdate,
    TripResponse,
    TripListResponse,
    TripStatusUpdate,
)


EDITABLE_STATUSES = frozenset({
    TripStatus.DRAFT.value,
    TripStatus.PLANNING.value,
    TripStatus.CONFIRMED.value,
})


ALLOWED_TRANSITIONS = {
    TripStatus.DRAFT.value: {
        TripStatus.PLANNING.value,
        TripStatus.CANCELLED.value,
    },
    TripStatus.PLANNING.value: {
        TripStatus.CONFIRMED.value,
        TripStatus.CANCELLED.value,
    },
    TripStatus.CONFIRMED.value: {
        TripStatus.IN_PROGRESS.value,
        TripStatus.CANCELLED.value,
    },
    TripStatus.IN_PROGRESS.value: {
        TripStatus.COMPLETED.value,
    },
    TripStatus.COMPLETED.value: {
        TripStatus.CLOSED.value,
    },
    TripStatus.CLOSED.value: set(),
    TripStatus.CANCELLED.value: set(),
}


def conflict(detail: str) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail=detail,
    )


def validate_trip_dates(start_date, end_date):

    if (
        start_date is not None
        and end_date is not None
        and end_date < start_date
    ):
        raise HTTPException(
            status_code=422,
            detail="End date cannot be before start date",
        )


def validate_pagination(limit: int, offset: int):

    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=422,
            detail="Limit must be between 1 and 100",
        )

    if offset < 0:
        raise HTTPException(
            status_code=422,
            detail="Offset cannot be negative",
        )


def require_active_parent_group(
    db: Session,
    group_id: UUID,
):

    group = group_repository.get_group_by_id(
        db,
        group_id,
    )

    if group is None or not group.is_active:
        raise access_denied()

    return group


def create_trip(
    db: Session,
    data: TripCreate,
    user_id: UUID,
) -> TripResponse:

    try:
        require_trip_creation_permission(
            db=db,
            user_id=user_id,
            group_id=data.group_id,
        )

        repository = TripRepository(db)

        validate_trip_dates(
            data.start_date,
            data.end_date,
        )

        trip = repository.create_trip(
            **data.model_dump(exclude={"my_origin"}),
            created_by=user_id,
            status=TripStatus.DRAFT.value,
            is_active=True,
        )

        organizer = repository.create_participant(
            trip_id=trip.id,
            user_id=user_id,
            role=TripRole.ORGANIZER.value,
            rsvp_status=RSVPStatus.CONFIRMED.value,
            is_active=True,
        )
        organizer.origin = data.my_origin or None

        repository.create_rsvp_history(
            participant_id=organizer.id,
            previous_status=None,
            new_status=RSVPStatus.CONFIRMED.value,
            changed_by=user_id,
            reason="Trip creator assigned as organizer",
        )

        audit.record(
            db, user_id, "trip.created", "trip", trip.id, trip_id=trip.id,
        )

        response = TripResponse.model_validate(trip)

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def get_trip_details(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
) -> TripResponse:

    trip, participant = require_trip_view(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
    )

    require_active_parent_group(
        db,
        trip.group_id,
    )

    return TripResponse.model_validate(trip)


def list_my_trips(
    db: Session,
    user_id: UUID,
    limit: int = 20,
    offset: int = 0,
) -> TripListResponse:

    require_active_user(db, user_id)

    validate_pagination(limit, offset)

    allowed_roles = [
        role.value
        for role in TripRole
        if is_trip_permission_allowed(
            role.value,
            Permission.TRIP_VIEW,
        )
    ]

    from app.modules.groups.models import Group

    filters = [
        TripParticipant.user_id == user_id,
        TripParticipant.is_active.is_(True),
        TripParticipant.role.in_(allowed_roles),
        Trip.is_active.is_(True),
        Group.is_active.is_(True),
    ]

    base_statement = (
        select(Trip)
        .join(
            TripParticipant,
            TripParticipant.trip_id == Trip.id,
        )
        .join(
            Group,
            Group.id == Trip.group_id,
        )
        .where(*filters)
    )

    total = db.scalar(
        select(func.count()).select_from(
            base_statement.subquery()
        )
    ) or 0

    statement = (
        base_statement
        .order_by(
            Trip.created_at.desc(),
            Trip.id,
        )
        .limit(limit)
        .offset(offset)
    )

    trips = db.scalars(statement).all()

    return TripListResponse(
        items=[
            TripResponse.model_validate(trip)
            for trip in trips
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def update_trip(
    db: Session,
    trip_id: UUID,
    data: TripUpdate,
    user_id: UUID,
) -> TripResponse:

    try:
        trip, participant = require_trip_update(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        if trip.status not in EDITABLE_STATUSES:
            raise conflict(
                "Trip cannot be edited in its current status"
            )

        repository = TripRepository(db)

        changes = data.model_dump(
            exclude_unset=True
        )

        start_date = changes.get(
            "start_date",
            trip.start_date,
        )

        end_date = changes.get(
            "end_date",
            trip.end_date,
        )

        validate_trip_dates(
            start_date,
            end_date,
        )

        capacity = changes.get(
            "capacity",
            trip.capacity,
        )

        confirmed_count = (
            repository.count_confirmed_participants(
                trip.id
            )
        )

        if (
            capacity is not None
            and capacity < confirmed_count
        ):
            raise conflict(
                "Capacity cannot be below the "
                "confirmed participant count"
            )

        if trip.status == TripStatus.CONFIRMED.value:

            destination = changes.get(
                "destination",
                trip.destination,
            )

            if (
                not destination
                or start_date is None
                or end_date is None
            ):
                raise conflict(
                    "Confirmed trips require destination "
                    "and travel dates"
                )

        if (
            "currency" in changes
            and changes["currency"] != trip.currency
            and trip.status == TripStatus.CONFIRMED.value
        ):
            raise conflict(
                "Currency cannot be changed after confirmation"
            )

        if changes.get("currency", trip.currency) != trip.currency and db.scalar(
            select(TripCostCommitment.id)
            .where(TripCostCommitment.trip_id == trip.id).limit(1)
        ):
            raise conflict(
                "Currency cannot be changed once costs are recorded"
            )

        previous_capacity = trip.capacity
        trip = repository.update_trip(
            trip,
            **changes,
        )

        audit.record(
            db, user_id, "trip.updated", "trip", trip.id,
            trip_id=trip.id, data={"changes": changes},
        )
        if previous_capacity and (trip.capacity is None or trip.capacity > previous_capacity):
            from app.modules.trips.rsvp_service import notify_waitlist  # imported here: that module imports this one
            notify_waitlist(db, repository, trip)

        response = TripResponse.model_validate(trip)

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def validate_status_transition(
    current_status: str,
    new_status: str,
):

    allowed = ALLOWED_TRANSITIONS.get(
        current_status,
        set(),
    )

    if new_status not in allowed:
        raise conflict(
            f"Invalid trip status transition: "
            f"{current_status} to {new_status}"
        )


def update_trip_status(
    db: Session,
    trip_id: UUID,
    data: TripStatusUpdate,
    user_id: UUID,
) -> TripResponse:

    try:
        new_status = data.status.value

        if new_status in {
            TripStatus.CLOSED.value,
            TripStatus.CANCELLED.value,
        }:
            trip, participant = require_trip_close(
                db=db,
                user_id=user_id,
                trip_id=trip_id,
            )
        else:
            trip, participant = require_trip_update(
                db=db,
                user_id=user_id,
                trip_id=trip_id,
            )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        if trip.status == new_status:
            response = TripResponse.model_validate(trip)
            db.commit()
            return response

        validate_status_transition(
            trip.status,
            new_status,
        )

        repository = TripRepository(db)

        if repository.count_active_organizers(trip.id) < 1:
            raise conflict(
                "Trip must have at least one active organizer"
            )

        if new_status == TripStatus.CONFIRMED.value:

            if (
                not trip.destination
                or trip.start_date is None
                or trip.end_date is None
            ):
                raise conflict(
                    "Destination and travel dates "
                    "are required before confirmation"
                )

            validate_trip_dates(
                trip.start_date,
                trip.end_date,
            )

            confirmed_count = (
                repository.count_confirmed_participants(
                    trip.id
                )
            )

            if confirmed_count < 1:
                raise conflict(
                    "At least one confirmed participant is required"
                )

            if (
                trip.capacity is not None
                and confirmed_count > trip.capacity
            ):
                raise conflict(
                    "Confirmed participants exceed trip capacity"
                )

        if new_status == TripStatus.CLOSED.value:
            raise conflict(
                "Trip closure requires financial "
                "reconciliation and closure validation"
            )

        if new_status == TripStatus.COMPLETED.value:
            live = db.scalars(select(GolfRound.name).where(GolfRound.trip_id == trip.id, GolfRound.status == "live")).all()
            if live:  # completing locks scoring for good, so unsent scores would be lost
                raise conflict(f"Finish these rounds first, so no score is lost: {', '.join(live)}")

        previous_status = trip.status

        trip = repository.update_trip_status(
            trip,
            new_status,
        )

        audit.record(
            db, user_id, "trip.status_changed", "trip", trip.id,
            trip_id=trip.id, reason=data.reason,
            data={"from": previous_status, "to": new_status},
        )

        response = TripResponse.model_validate(trip)

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def cancel_trip(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
) -> TripResponse:

    return update_trip_status(
        db=db,
        trip_id=trip_id,
        data=TripStatusUpdate(
            status=TripStatus.CANCELLED
        ),
        user_id=user_id,
    )
