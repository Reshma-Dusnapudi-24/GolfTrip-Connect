from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modules.audit import service as audit
from app.modules.groups import repository
from app.modules.groups.schemas import (
    GroupCreate,
    GroupResponse,
    GroupRole,
    GroupListItem,
    GroupListResponse,
)


def create_group(
    db: Session,
    data: GroupCreate,
    user_id: UUID,
) -> GroupResponse:

    try:
        user = repository.get_active_user_by_id(
            db,
            user_id,
        )

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Active user required",
            )

        group = repository.create_group(
            db,
            name=data.name,
            description=data.description,
            created_by=user_id,
        )

        repository.create_membership(
            db,
            group_id=group.id,
            user_id=user_id,
            role=GroupRole.ORGANIZER,
        )

        response = GroupResponse.model_validate(group)

        audit.record(db, user_id, "group.created", "group", group.id, group_id=group.id)
        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def list_my_groups(
    db: Session,
    user_id: UUID,
) -> GroupListResponse:

    records = repository.list_user_groups(
        db,
        user_id,
    )

    items = [
        GroupListItem(
            **GroupResponse.model_validate(
                group
            ).model_dump(),
            role=role,
        )
        for group, role in records
    ]

    return GroupListResponse(
        items=items,
        total=len(items),
    )


from app.modules.authorization.permissions import Permission
from app.modules.authorization.service import (
    require_group_permission,
)
from app.modules.groups.schemas import GroupUpdate


def get_group_details(
    db: Session,
    group_id: UUID,
    user_id: UUID,
) -> GroupResponse:

    require_group_permission(
        db=db,
        user_id=user_id,
        group_id=group_id,
        permission=Permission.GROUP_VIEW,
    )

    group = repository.get_group_by_id(
        db,
        group_id,
    )

    if group is None:
        raise HTTPException(
            status_code=404,
            detail="Group not found",
        )

    return GroupResponse.model_validate(group)


def update_group(
    db: Session,
    group_id: UUID,
    data: GroupUpdate,
    user_id: UUID,
) -> GroupResponse:

    try:
        group = repository.lock_active_group(db, group_id)

        if group is None:
            raise HTTPException(
                status_code=403,
                detail="Group unavailable or access denied",
            )

        require_group_permission(
            db=db,
            user_id=user_id,
            group_id=group_id,
            permission=Permission.GROUP_UPDATE,
        )

        changes = data.model_dump(
            exclude_unset=True
        )

        if changes:
            group = repository.update_group(
                db,
                group,
                changes,
            )

        response = GroupResponse.model_validate(
            group
        )

        audit.record(db, user_id, "group.updated", "group", group_id, group_id=group_id, data={"fields": sorted(changes)})
        db.commit()

        return response

    except Exception:
        db.rollback()
        raise


def deactivate_group(
    db: Session,
    group_id: UUID,
    user_id: UUID,
) -> GroupResponse:

    try:
        group = repository.lock_active_group(db, group_id)

        if group is None:
            raise HTTPException(
                status_code=403,
                detail="Group unavailable or access denied",
            )

        membership = require_group_permission(
            db=db,
            user_id=user_id,
            group_id=group_id,
            permission=Permission.GROUP_UPDATE,
        )

        if membership.role != GroupRole.ORGANIZER.value:
            raise HTTPException(
                status_code=403,
                detail="Only an organizer can deactivate a group",
            )

        group = repository.deactivate_group(
            db,
            group,
        )
        audit.record(db, user_id, "group.deactivated", "group", group_id, group_id=group_id)

        response = GroupResponse.model_validate(
            group
        )

        db.commit()

        return response

    except Exception:
        db.rollback()
        raise
