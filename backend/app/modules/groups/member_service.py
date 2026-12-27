from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from sqlalchemy import select

from app.modules.finance.ledger import load_facts
from app.modules.finance.models import ParticipantObligation
from app.modules.trips.authorization import is_trip_permission_allowed
from app.modules.trips.models import Trip, TripParticipant
from app.modules.trips.participant_service import revoke_seat
from app.modules.trips.repository import TripRepository
from app.modules.audit import service as audit
from app.modules.groups import repository
from app.modules.identity.repository import get_user_by_email
from app.modules.groups.models import Group

from app.modules.groups.schemas import (
    GroupRole,
    GroupMemberAdd,
    GroupMemberRoleUpdate,
    GroupMemberResponse,
    GroupMemberListResponse,
    GroupMemberListItem,
)

from app.modules.authorization.permissions import Permission

from app.modules.authorization.service import (
    require_group_permission,
)


def lock_active_group(
    db: Session,
    group_id: UUID,
) -> Group:

    group = repository.lock_active_group(db, group_id)

    if group is None:
        raise HTTPException(
            status_code=403,
            detail="Group unavailable or access denied",
        )

    return group


def list_members(
    db: Session,
    group_id: UUID,
    user_id: UUID,
) -> GroupMemberListResponse:

    require_group_permission(
        db=db,
        user_id=user_id,
        group_id=group_id,
        permission=Permission.GROUP_VIEW,
    )

    members = repository.list_group_members_with_names(
        db,
        group_id,
    )

    items = [
        GroupMemberListItem(
            **GroupMemberResponse.model_validate(
                membership
            ).model_dump(),
            first_name=first_name,
            last_name=last_name,
            display_name=f"{first_name} {last_name}".strip(),
        )
        for membership, first_name, last_name in members
    ]

    return GroupMemberListResponse(
        items=items,
        total=len(items),
    )


def add_member(
    db: Session,
    group_id: UUID,
    data: GroupMemberAdd,
    user_id: UUID,
) -> GroupMemberResponse:

    try:
        lock_active_group(db, group_id)

        require_group_permission(
            db=db,
            user_id=user_id,
            group_id=group_id,
            permission=Permission.GROUP_INVITE,
        )

        if data.email is not None:
            target_user = get_user_by_email(
                db,
                str(data.email),
            )
        else:
            target_user = repository.get_active_user_by_id(
                db,
                data.user_id,
            )

        if target_user is None or not target_user.is_active:
            raise HTTPException(
                status_code=404,
                detail="Active user not found",
            )

        membership = repository.get_membership(
            db,
            group_id,
            target_user.id,
        )

        if membership is not None:

            if membership.is_active:
                raise HTTPException(
                    status_code=409,
                    detail="User is already a group member",
                )

            membership = repository.reactivate_membership(
                db,
                membership,
                data.role,
            )

        else:
            membership = repository.create_membership(
                db,
                group_id,
                target_user.id,
                data.role,
            )

        response = GroupMemberResponse.model_validate(
            membership
        )

        audit.record(
            db, user_id, "group.member_added", "group_member", membership.id,
            group_id=group_id, data={"role": membership.role},
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def protect_last_organizer(
    db: Session,
    group_id: UUID,
    membership,
) -> None:

    if membership.role != GroupRole.ORGANIZER.value:
        return

    members = repository.list_group_members(
        db,
        group_id,
    )

    organizer_count = sum(
        1 for member in members
        if member.role == GroupRole.ORGANIZER.value
    )

    if organizer_count <= 1:
        raise HTTPException(
            status_code=409,
            detail="Group must retain at least one active organizer",
        )


def update_member_role(
    db: Session,
    group_id: UUID,
    target_user_id: UUID,
    data: GroupMemberRoleUpdate,
    user_id: UUID,
) -> GroupMemberResponse:

    try:
        lock_active_group(db, group_id)

        require_group_permission(
            db=db,
            user_id=user_id,
            group_id=group_id,
            permission=Permission.GROUP_MANAGE_MEMBERS,
        )

        membership = repository.get_membership(
            db,
            group_id,
            target_user_id,
        )

        target_user = repository.get_active_user_by_id(
            db,
            target_user_id,
        )

        if (
            membership is None
            or not membership.is_active
            or target_user is None
        ):
            raise HTTPException(
                status_code=404,
                detail="Active group member not found",
            )

        if data.role != GroupRole.ORGANIZER:
            protect_last_organizer(
                db,
                group_id,
                membership,
            )

        membership = repository.update_member_role(
            db,
            membership,
            data.role,
        )

        response = GroupMemberResponse.model_validate(
            membership
        )

        audit.record(
            db, user_id, "group.member_role_changed", "group_member", membership.id,
            group_id=group_id, data={"role": membership.role},
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def _seats(db: Session, group_id: UUID, target_user_id: UUID):
    return db.execute(select(TripParticipant, Trip).join(Trip, Trip.id == TripParticipant.trip_id).where(
        Trip.group_id == group_id, Trip.is_active.is_(True), TripParticipant.user_id == target_user_id,
        TripParticipant.is_active.is_(True)).order_by(Trip.start_date, Trip.name)).all()


def trip_access(db: Session, group_id: UUID, target_user_id: UUID, user_id: UUID) -> list[dict]:
    """What a member can still reach through trips, so whoever removes them can decide about each one."""
    require_group_permission(db=db, user_id=user_id, group_id=group_id, permission=Permission.GROUP_MANAGE_MEMBERS)
    repository_ = TripRepository(db)
    out = []
    for seat, trip in _seats(db, group_id, target_user_id):
        mine = repository_.get_participant(trip_id=trip.id, user_id=user_id)
        owes = None  # money is shown only to someone who may see this trip's finances
        if mine is not None and is_trip_permission_allowed(mine.role, Permission.FINANCE_VIEW_ALL):
            owes = any(f.balance > 0 for f in load_facts(db, ParticipantObligation.participant_id == seat.id))
        out.append({"trip_id": trip.id, "trip_name": trip.name, "status": trip.status, "role": seat.role,
                    "only_organizer": seat.role == "organizer" and repository_.count_active_organizers(trip.id) <= 1,
                    "owes_money": owes})
    return out


def _revoke_trips(db: Session, group_id: UUID, target_user_id: UUID, actor_id: UUID, trip_ids: list[UUID]) -> None:
    seats = {trip.id: (seat, trip) for seat, trip in _seats(db, group_id, target_user_id)}
    if set(trip_ids) - set(seats):
        raise HTTPException(status_code=409, detail="That person has no active place on one of those trips")
    for trip_id in dict.fromkeys(trip_ids):
        seat, trip = seats[trip_id]
        revoke_seat(db, TripRepository(db), trip, seat, actor_id, "Removed from the group")


def remove_member(
    db: Session,
    group_id: UUID,
    target_user_id: UUID,
    user_id: UUID,
    revoke_trips: list[UUID] | None = None,
) -> GroupMemberResponse:

    try:
        lock_active_group(db, group_id)

        require_group_permission(
            db=db,
            user_id=user_id,
            group_id=group_id,
            permission=Permission.GROUP_MANAGE_MEMBERS,
        )

        membership = repository.get_membership(
            db,
            group_id,
            target_user_id,
        )

        if membership is None or not membership.is_active:
            raise HTTPException(
                status_code=404,
                detail="Active membership not found",
            )

        protect_last_organizer(
            db,
            group_id,
            membership,
        )

        membership = repository.deactivate_membership(
            db,
            membership,
        )

        _revoke_trips(db, group_id, target_user_id, user_id, revoke_trips or [])

        response = GroupMemberResponse.model_validate(
            membership
        )

        audit.record(
            db, user_id, "group.member_removed", "group_member", membership.id,
            group_id=group_id, data={"role": membership.role},
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise
