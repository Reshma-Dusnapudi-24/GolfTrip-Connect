from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.modules.authorization.enums import Role, ScopeType
from app.modules.authorization.permissions import Permission
from app.modules.authorization.models import GroupMembership

from app.modules.authorization.repository import (
    get_active_group_membership,
)

from app.modules.authorization.policies.access_policy import (
    is_scoped_permission_allowed,
)


def has_group_permission(
    db: Session,
    user_id: UUID,
    group_id: UUID,
    permission: Permission,
) -> bool:

    membership = get_active_group_membership(
        db=db,
        group_id=group_id,
        user_id=user_id,
    )

    if membership is None:
        return False

    try:
        role = Role(membership.role)
    except ValueError:
        return False

    return is_scoped_permission_allowed(
        role=role,
        scope=ScopeType.GROUP,
        permission=permission,
    )


def require_group_permission(
    db: Session,
    user_id: UUID,
    group_id: UUID,
    permission: Permission,
) -> GroupMembership:

    membership = get_active_group_membership(
        db=db,
        group_id=group_id,
        user_id=user_id,
    )

    if membership is not None:
        try:
            role = Role(membership.role)
        except ValueError:
            role = None

        if role is not None and is_scoped_permission_allowed(
            role=role,
            scope=ScopeType.GROUP,
            permission=permission,
        ):
            return membership

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to access this group.",
    )
