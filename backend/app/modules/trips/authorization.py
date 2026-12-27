from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modules.authorization.enums import Role, ScopeType
from app.modules.authorization.permissions import Permission
from app.modules.authorization.service import require_group_permission

from app.modules.authorization.policies.access_policy import (
    is_scoped_permission_allowed,
)

from app.modules.authorization.policies.permission_scope_policy import (
    TRIP_PERMISSIONS,
)
from app.modules.groups import repository as group_repository

from app.modules.trips.models import Trip, TripParticipant
from app.modules.trips.repository import TripRepository




def access_denied() -> HTTPException:

    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Trip unavailable or access denied",
    )


def require_active_user(
    db: Session,
    user_id: UUID,
):

    user = group_repository.get_active_user_by_id(
        db,
        user_id,
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Active user required",
        )

    return user


def require_trip_creation_permission(
    db: Session,
    user_id: UUID,
    group_id: UUID,
):

    require_active_user(db, user_id)

    group = group_repository.lock_active_group(
        db,
        group_id,
    )

    if group is None:
        raise access_denied()

    membership = require_group_permission(
        db=db,
        user_id=user_id,
        group_id=group_id,
        permission=Permission.TRIP_CREATE,
    )

    return group, membership


def is_trip_permission_allowed(
    role,
    permission: Permission,
) -> bool:

    if permission not in TRIP_PERMISSIONS:
        return False

    try:
        parsed_role = Role(role)

    except (ValueError, TypeError):
        return False

    return is_scoped_permission_allowed(
        role=parsed_role,
        scope=ScopeType.TRIP,
        permission=permission,
    )


def require_active_trip(
    db: Session,
    trip_id: UUID,
    for_update: bool = False,
) -> Trip:

    repository = TripRepository(db)

    candidate = repository.get_trip(
        trip_id=trip_id,
    )

    if candidate is None:
        raise access_denied()

    group_id = candidate.group_id

    if for_update:

        group = group_repository.lock_active_group(
            db,
            group_id,
        )

    else:

        group = group_repository.get_group_by_id(
            db,
            group_id,
        )

    if group is None or not group.is_active:
        raise access_denied()

    trip = repository.get_trip(
        trip_id=trip_id,
        for_update=for_update,
    )

    if trip is None:
        raise access_denied()

    if trip.group_id != group_id:
        raise access_denied()

    return trip


def require_trip_permission(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
    permission: Permission,
    for_update: bool = False,
) -> tuple[Trip, TripParticipant]:

    require_active_user(db, user_id)

    if permission not in TRIP_PERMISSIONS:
        raise access_denied()

    repository = TripRepository(db)

    # Reject unauthorized requests before acquiring locks.
    candidate = repository.get_participant(
        trip_id=trip_id,
        user_id=user_id,
    )

    if candidate is None:
        raise access_denied()

    if not is_trip_permission_allowed(
        candidate.role,
        permission,
    ):
        raise access_denied()

    # Consistent lock order:
    # Group -> Trip -> Participant.
    trip = require_active_trip(
        db=db,
        trip_id=trip_id,
        for_update=for_update,
    )

    participant = repository.get_participant(
        trip_id=trip_id,
        user_id=user_id,
        for_update=for_update,
    )

    if participant is None:
        raise access_denied()

    # Revalidate permission after acquiring locks.
    if not is_trip_permission_allowed(
        participant.role,
        permission,
    ):
        raise access_denied()

    return trip, participant


def has_trip_permission(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
    permission: Permission,
) -> bool:

    try:

        require_trip_permission(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
            permission=permission,
        )

        return True

    except HTTPException as exc:

        if exc.status_code in (401, 403, 404):
            return False

        raise


def require_trip_view(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
) -> tuple[Trip, TripParticipant]:

    return require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_VIEW,
    )


def require_trip_update(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
) -> tuple[Trip, TripParticipant]:

    return require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_UPDATE,
        for_update=True,
    )


def require_participant_management(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
) -> tuple[Trip, TripParticipant]:

    return require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_MANAGE_PARTICIPANTS,
        for_update=True,
    )


def require_role_management(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
) -> tuple[Trip, TripParticipant]:

    return require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_MANAGE_ROLES,
        for_update=True,
    )


def require_trip_close(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
) -> tuple[Trip, TripParticipant]:

    return require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_CLOSE,
        for_update=True,
    )


def require_own_rsvp(
    db: Session,
    user_id: UUID,
    trip_id: UUID,
) -> tuple[Trip, TripParticipant]:

    return require_trip_permission(
        db=db,
        user_id=user_id,
        trip_id=trip_id,
        permission=Permission.TRIP_RSVP,
        for_update=True,
    )
