from uuid import UUID

from fastapi import APIRouter, Depends, status, Query
from sqlalchemy.orm import Session

from app.database.session import get_db

from app.modules.identity.models import User
from app.modules.identity.dependencies import (
    get_current_user,
)

from app.modules.groups import service
from app.modules.groups.schemas import (
    GroupCreate,
    GroupUpdate,
    GroupResponse,
    GroupListResponse,
)


router = APIRouter(
    prefix="/groups",
    tags=["Groups"],
)


@router.post(
    "",
    response_model=GroupResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_group(
    data: GroupCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupResponse:

    return service.create_group(
        db=db,
        data=data,
        user_id=current_user.id,
    )


@router.get(
    "",
    response_model=GroupListResponse,
)
def list_my_groups(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupListResponse:

    return service.list_my_groups(
        db=db,
        user_id=current_user.id,
    )


@router.get(
    "/{group_id}",
    response_model=GroupResponse,
)
def get_group_details(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupResponse:

    return service.get_group_details(
        db=db,
        group_id=group_id,
        user_id=current_user.id,
    )


@router.patch(
    "/{group_id}",
    response_model=GroupResponse,
)
def update_group(
    group_id: UUID,
    data: GroupUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupResponse:

    return service.update_group(
        db=db,
        group_id=group_id,
        data=data,
        user_id=current_user.id,
    )


@router.delete(
    "/{group_id}",
    response_model=GroupResponse,
)
def deactivate_group(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupResponse:

    return service.deactivate_group(
        db=db,
        group_id=group_id,
        user_id=current_user.id,
    )


from app.modules.groups import member_service

from app.modules.groups.schemas import (
    GroupMemberAdd,
    GroupMemberRoleUpdate,
    GroupMemberResponse,
    GroupMemberListResponse,
)


@router.get(
    "/{group_id}/members",
    response_model=GroupMemberListResponse,
)
def list_group_members(
    group_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupMemberListResponse:

    return member_service.list_members(
        db=db,
        group_id=group_id,
        user_id=current_user.id,
    )


@router.post(
    "/{group_id}/members",
    response_model=GroupMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_group_member(
    group_id: UUID,
    data: GroupMemberAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupMemberResponse:

    return member_service.add_member(
        db=db,
        group_id=group_id,
        data=data,
        user_id=current_user.id,
    )


@router.patch(
    "/{group_id}/members/{user_id}",
    response_model=GroupMemberResponse,
)
def update_group_member_role(
    group_id: UUID,
    user_id: UUID,
    data: GroupMemberRoleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupMemberResponse:

    return member_service.update_member_role(
        db=db,
        group_id=group_id,
        target_user_id=user_id,
        data=data,
        user_id=current_user.id,
    )


@router.get("/{group_id}/members/{user_id}/trip-access")
def member_trip_access(
    group_id: UUID,
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[dict]:

    return member_service.trip_access(db, group_id, user_id, current_user.id)


@router.delete(
    "/{group_id}/members/{user_id}",
    response_model=GroupMemberResponse,
)
def remove_group_member(
    group_id: UUID,
    user_id: UUID,
    revoke_trip: list[UUID] = Query(default=[]),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> GroupMemberResponse:

    return member_service.remove_member(
        db=db,
        group_id=group_id,
        target_user_id=user_id,
        user_id=current_user.id,
        revoke_trips=revoke_trip,
    )
