from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.modules.audit import service as audit
from app.modules.decisions.service import tell_new_voters
from app.modules.notifications.service import notify
from app.modules.trips.authorization import (
    access_denied,
    require_active_user,
    require_trip_permission,
    require_participant_management,
    require_role_management,
)

from app.modules.authorization.permissions import Permission

from app.modules.trips.enums import (
    TripRole,
    RSVPStatus,
    TripStatus,
)

from app.modules.trips.repository import TripRepository

from app.modules.groups import repository as groups
from app.modules.planning.service import release_assignments
from app.modules.trips.rsvp_service import notify_waitlist

from app.modules.trips.schemas import (
    TripParticipantsBulkCreate,
    TripParticipantsBulkResponse,
    TripParticipantCreate,
    TripParticipantRoleUpdate,
    TripParticipantResponse,
)

from app.modules.trips.service import (
    conflict,
    require_active_parent_group,
)


STANDARD_ROLES = frozenset({
    TripRole.PLAYER.value,
    TripRole.GUEST.value,
    TripRole.SPECTATOR.value,
})


PRIVILEGED_ROLES = frozenset({
    TripRole.ORGANIZER.value,
    TripRole.CO_ORGANIZER.value,
    TripRole.FINANCIAL_COORDINATOR.value,
    TripRole.CAPTAIN.value,
})


MANAGEABLE_STATUSES = frozenset({
    TripStatus.DRAFT.value,
    TripStatus.PLANNING.value,
})


def require_roster_editable(trip):

    if trip.status not in MANAGEABLE_STATUSES:
        raise conflict(
            "Roster changes require a draft or planning trip"
        )


def can_manage_participant_role(
    actor_role: str,
    target_role: str,
) -> bool:

    if target_role not in (
        STANDARD_ROLES | PRIVILEGED_ROLES
    ):
        return False

    if actor_role == TripRole.ORGANIZER.value:
        return True

    if actor_role == TripRole.CO_ORGANIZER.value:
        return target_role in STANDARD_ROLES

    return False


def require_assignable_role(
    actor_role: str,
    target_role: str,
):

    if not can_manage_participant_role(
        actor_role,
        target_role,
    ):
        raise access_denied()


def protect_last_organizer(
    repository: TripRepository,
    trip_id: UUID,
    participant,
):

    if (
        participant.role == TripRole.ORGANIZER.value
        and participant.is_active
        and repository.count_active_organizers(trip_id) <= 1
    ):
        raise conflict(
            "The last active organizer cannot be removed or demoted"
        )


def validate_role_capacity(
    repository: TripRepository,
    trip,
    participant,
    new_role: str,
):

    if (
        participant.rsvp_status == RSVPStatus.CONFIRMED.value
        and participant.role == TripRole.SPECTATOR.value
        and new_role != TripRole.SPECTATOR.value
        and trip.capacity is not None
    ):

        confirmed_count = (
            repository.count_confirmed_participants(
                trip.id
            )
        )

        if confirmed_count >= trip.capacity:
            raise conflict(
                "Role change would exceed trip capacity"
            )


def _join(db: Session, repository: TripRepository, trip, new_user_id: UUID, role: str, actor_id: UUID):
    """A new seat. They are invited, never confirmed: only they can say they are coming."""
    participant = repository.create_participant(
        trip_id=trip.id,
        user_id=new_user_id,
        role=role,
        rsvp_status=RSVPStatus.INVITED.value,
        is_active=True,
    )
    repository.create_rsvp_history(
        participant_id=participant.id,
        previous_status=None,
        new_status=RSVPStatus.INVITED.value,
        changed_by=actor_id,
        reason="Participant added to trip",
    )
    audit.record(
        db, actor_id, "participant.added", "participant", participant.id,
        trip_id=trip.id, data={"role": role},
    )
    _tell_invited(db, trip, new_user_id)
    return participant


def _tell_invited(db: Session, trip, user_id: UUID) -> None:
    notify(
        db, [user_id], "trip_invited", f"You're invited: {trip.name}",
        "Open the trip to respond to the invitation.",
        trip_id=trip.id, link=f"/trips/{trip.id}",
    )


def _restore(db: Session, repository: TripRepository, trip, participant, actor_id: UUID) -> None:
    previous_status = participant.rsvp_status
    repository.update_participant_rsvp(participant, RSVPStatus.INVITED.value)
    repository.reactivate_participant(participant)
    repository.create_rsvp_history(
        participant_id=participant.id,
        previous_status=previous_status,
        new_status=RSVPStatus.INVITED.value,
        changed_by=actor_id,
        reason="Participant reactivated",
    )
    audit.record(
        db, actor_id, "participant.reactivated", "participant",
        participant.id, trip_id=trip.id,
    )
    _tell_invited(db, trip, participant.user_id)


def add_participants(
    db: Session,
    trip_id: UUID,
    data: TripParticipantsBulkCreate,
    user_id: UUID,
) -> TripParticipantsBulkResponse:
    """Adds several group members at once, all or none. Anyone already on the trip is left as they are."""
    try:
        trip, actor = require_participant_management(db=db, user_id=user_id, trip_id=trip_id)
        require_active_parent_group(db, trip.group_id)
        require_roster_editable(trip)
        require_assignable_role(actor.role, TripRole.PLAYER.value)

        repository = TripRepository(db)
        added, restored, already, joined = [], [], [], []
        for new_user_id in dict.fromkeys(data.user_ids):
            membership = groups.get_membership(db, trip.group_id, new_user_id)
            if membership is None or not membership.is_active:
                raise conflict("Only current members of this trip's group can be added here. Invite anyone else by email.")
            require_active_user(db, new_user_id)
            participant = repository.get_participant(
                trip_id=trip_id, user_id=new_user_id, include_inactive=True, for_update=True)
            if participant is None:
                participant = _join(db, repository, trip, new_user_id, TripRole.PLAYER.value, user_id)
                added.append(new_user_id)
            elif participant.is_active:
                already.append(new_user_id)
                continue
            else:
                require_assignable_role(actor.role, participant.role)
                _restore(db, repository, trip, participant, user_id)
                restored.append(new_user_id)
            joined.append(participant)

        tell_new_voters(db, trip_id, joined)
        db.commit()
        return TripParticipantsBulkResponse(added=added, restored=restored, already_on_trip=already)

    except Exception:
        db.rollback()
        raise


def revoke_seat(db: Session, repository: TripRepository, trip, participant, actor_id: UUID, reason: str) -> None:
    """Ends someone's access to a trip. Their votes, obligations, payments and history all stay."""
    protect_last_organizer(repository, trip.id, participant)
    repository.deactivate_participant(participant)
    release_assignments(db, trip, participant, actor_id)
    if participant.rsvp_status == RSVPStatus.CONFIRMED.value:
        notify_waitlist(db, repository, trip)
    audit.record(db, actor_id, "participant.removed", "participant", participant.id, trip_id=trip.id, reason=reason)


def add_participant(
    db: Session,
    trip_id: UUID,
    data: TripParticipantCreate,
    user_id: UUID,
) -> TripParticipantResponse:

    try:
        trip, actor = require_participant_management(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        require_roster_editable(trip)

        target_role = data.role.value

        require_assignable_role(
            actor.role,
            target_role,
        )

        require_active_user(
            db,
            data.user_id,
        )

        repository = TripRepository(db)

        existing = repository.get_participant(
            trip_id=trip_id,
            user_id=data.user_id,
            include_inactive=True,
            for_update=True,
        )

        if existing is not None:

            if existing.is_active:
                raise conflict(
                    "User is already a trip participant"
                )

            raise conflict(
                "Participant already exists. "
                "Use the reactivation operation."
            )

        participant = _join(db, repository, trip, data.user_id, target_role, user_id)
        tell_new_voters(db, trip_id, [participant])

        response = TripParticipantResponse.model_validate(
            participant
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def list_trip_participants(
    db: Session,
    trip_id: UUID,
    user_id: UUID,
    include_inactive: bool = False,
) -> list[TripParticipantResponse]:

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

    if (
        include_inactive
        and actor.role != TripRole.ORGANIZER.value
    ):
        raise access_denied()

    repository = TripRepository(db)

    participants = repository.list_participants(
        trip_id=trip_id,
        include_inactive=include_inactive,
    )

    return [
        TripParticipantResponse.model_validate(participant)
        for participant in participants
    ]


def get_trip_participant(
    db: Session,
    trip_id: UUID,
    participant_id: UUID,
    user_id: UUID,
) -> TripParticipantResponse:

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

    participant = repository.get_participant_by_id(
        trip_id=trip_id,
        participant_id=participant_id,
    )

    if participant is None:
        raise access_denied()

    return TripParticipantResponse.model_validate(
        participant
    )


def update_participant_role(
    db: Session,
    trip_id: UUID,
    participant_id: UUID,
    data: TripParticipantRoleUpdate,
    user_id: UUID,
) -> TripParticipantResponse:

    try:
        trip, actor = require_role_management(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        repository = TripRepository(db)

        participant = repository.get_participant_by_id(
            trip_id=trip_id,
            participant_id=participant_id,
            for_update=True,
        )

        if participant is None:
            raise access_denied()

        require_active_user(
            db,
            participant.user_id,
        )

        new_role = data.role.value

        require_assignable_role(
            actor.role,
            participant.role,
        )

        require_assignable_role(
            actor.role,
            new_role,
        )


        if participant.role == new_role:

            response = TripParticipantResponse.model_validate(
                participant
            )

            db.commit()

            return response

        if (
            participant.role == TripRole.ORGANIZER.value
            and new_role != TripRole.ORGANIZER.value
        ):
            protect_last_organizer(
                repository,
                trip_id,
                participant,
            )

        validate_role_capacity(
            repository,
            trip,
            participant,
            new_role,
        )

        previous_role = participant.role

        participant = repository.update_participant_role(
            participant,
            new_role,
        )

        audit.record(
            db, user_id, "participant.role_changed", "participant",
            participant.id, trip_id=trip_id, reason=data.reason,
            data={"from": previous_role, "to": new_role},
        )

        response = TripParticipantResponse.model_validate(
            participant
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def remove_participant(
    db: Session,
    trip_id: UUID,
    participant_id: UUID,
    user_id: UUID,
) -> TripParticipantResponse:

    try:
        trip, actor = require_participant_management(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        repository = TripRepository(db)

        participant = repository.get_participant_by_id(
            trip_id=trip_id,
            participant_id=participant_id,
            for_update=True,
        )

        if participant is None:
            raise access_denied()

        require_assignable_role(
            actor.role,
            participant.role,
        )

        protect_last_organizer(
            repository,
            trip_id,
            participant,
        )

        participant = repository.deactivate_participant(
            participant
        )
        release_assignments(db, trip, participant, user_id)
        if participant.rsvp_status == RSVPStatus.CONFIRMED.value:
            notify_waitlist(db, repository, trip)

        audit.record(
            db, user_id, "participant.removed", "participant",
            participant.id, trip_id=trip_id,
        )

        response = TripParticipantResponse.model_validate(
            participant
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def reactivate_participant(
    db: Session,
    trip_id: UUID,
    participant_id: UUID,
    user_id: UUID,
) -> TripParticipantResponse:

    try:
        trip, actor = require_participant_management(
            db=db,
            user_id=user_id,
            trip_id=trip_id,
        )

        require_active_parent_group(
            db,
            trip.group_id,
        )

        require_roster_editable(trip)

        repository = TripRepository(db)

        participant = repository.get_participant_by_id(
            trip_id=trip_id,
            participant_id=participant_id,
            include_inactive=True,
            for_update=True,
        )

        if participant is None:
            raise access_denied()

        require_assignable_role(
            actor.role,
            participant.role,
        )

        require_active_user(
            db,
            participant.user_id,
        )

        if participant.is_active:
            raise conflict(
                "Participant is already active"
            )

        _restore(db, repository, trip, participant, user_id)
        tell_new_voters(db, trip_id, [participant])

        response = TripParticipantResponse.model_validate(
            participant
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise
