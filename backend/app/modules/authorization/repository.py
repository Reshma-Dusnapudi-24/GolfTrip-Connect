from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.authorization.models import GroupMembership
from app.modules.groups.models import Group
from app.modules.identity.models import User


def get_active_group_membership(
    db: Session,
    group_id: UUID,
    user_id: UUID,
) -> GroupMembership | None:

    statement = (
        select(GroupMembership)
        .join(
            Group,
            Group.id == GroupMembership.group_id,
        )
        .join(
            User,
            User.id == GroupMembership.user_id,
        )
        .where(
            GroupMembership.group_id == group_id,
            GroupMembership.user_id == user_id,
            GroupMembership.is_active.is_(True),
            Group.is_active.is_(True),
            User.is_active.is_(True),
        )
    )

    return db.execute(
        statement
    ).scalar_one_or_none()
