from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.groups.models import Group
from app.modules.authorization.models import GroupMembership
from app.modules.identity.models import User
from app.modules.groups.schemas import GroupRole


def create_group(
    db: Session,
    name: str,
    description: str | None,
    created_by: UUID,
) -> Group:

    group = Group(
        name=name,
        description=description,
        created_by=created_by,
    )

    db.add(group)
    db.flush()

    return group


def get_group_by_id(
    db: Session,
    group_id: UUID,
    active_only: bool = True,
) -> Group | None:

    statement = select(Group).where(
        Group.id == group_id
    )

    if active_only:
        statement = statement.where(
            Group.is_active.is_(True)
        )

    return db.scalar(statement)


def list_user_groups(
    db: Session,
    user_id: UUID,
) -> list[tuple[Group, str]]:

    statement = (
        select(Group, GroupMembership.role)
        .join(
            GroupMembership,
            GroupMembership.group_id == Group.id,
        )
        .join(
            User,
            User.id == GroupMembership.user_id,
        )
        .where(
            GroupMembership.user_id == user_id,
            GroupMembership.is_active.is_(True),
            Group.is_active.is_(True),
            User.is_active.is_(True),
        )
        .order_by(
            Group.created_at.desc(),
            Group.id,
        )
    )

    return [
        (group, role)
        for group, role in db.execute(statement).all()
    ]


def update_group(
    db: Session,
    group: Group,
    changes: dict,
) -> Group:

    allowed_fields = {"name", "description"}

    if not changes.keys() <= allowed_fields:
        raise ValueError("Unsupported group update field")

    for field, value in changes.items():
        setattr(group, field, value)

    db.flush()
    db.refresh(group)

    return group


def deactivate_group(
    db: Session,
    group: Group,
) -> Group:

    group.is_active = False

    db.flush()
    db.refresh(group)

    return group


def create_membership(
    db: Session,
    group_id: UUID,
    user_id: UUID,
    role: GroupRole,
) -> GroupMembership:

    membership = GroupMembership(
        group_id=group_id,
        user_id=user_id,
        role=role.value,
    )

    db.add(membership)
    db.flush()

    return membership


def get_membership(
    db: Session,
    group_id: UUID,
    user_id: UUID,
) -> GroupMembership | None:

    statement = select(GroupMembership).where(
        GroupMembership.group_id == group_id,
        GroupMembership.user_id == user_id,
    )

    return db.scalar(statement)


def list_group_members(
    db: Session,
    group_id: UUID,
    active_only: bool = True,
) -> list[GroupMembership]:

    statement = (
        select(GroupMembership)
        .join(
            User,
            User.id == GroupMembership.user_id,
        )
        .where(
            GroupMembership.group_id == group_id
        )
    )

    if active_only:
        statement = statement.where(
            GroupMembership.is_active.is_(True),
            User.is_active.is_(True),
        )

    statement = statement.order_by(
        GroupMembership.joined_at,
        GroupMembership.id,
    )

    return list(db.scalars(statement).all())


def update_member_role(
    db: Session,
    membership: GroupMembership,
    role: GroupRole,
) -> GroupMembership:

    membership.role = role.value

    db.flush()
    db.refresh(membership)

    return membership


def deactivate_membership(
    db: Session,
    membership: GroupMembership,
) -> GroupMembership:

    membership.is_active = False

    db.flush()
    db.refresh(membership)

    return membership


def reactivate_membership(
    db: Session,
    membership: GroupMembership,
    role: GroupRole,
) -> GroupMembership:

    membership.is_active = True
    membership.role = role.value

    db.flush()
    db.refresh(membership)

    return membership


def get_active_user_by_id(
    db: Session,
    user_id: UUID,
) -> User | None:

    statement = select(User).where(
        User.id == user_id,
        User.is_active.is_(True),
    )

    return db.scalar(statement)



def lock_active_group(
    db: Session,
    group_id: UUID,
) -> Group | None:

    return db.execute(
        select(Group)
        .where(
            Group.id == group_id,
            Group.is_active.is_(True),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one_or_none()


def list_group_members_with_names(
    db: Session,
    group_id: UUID,
) -> list[tuple[GroupMembership, str, str]]:

    statement = (
        select(
            GroupMembership,
            User.first_name,
            User.last_name,
        )
        .join(
            User,
            User.id == GroupMembership.user_id,
        )
        .where(
            GroupMembership.group_id == group_id,
            GroupMembership.is_active.is_(True),
            User.is_active.is_(True),
        )
        .order_by(
            GroupMembership.joined_at,
            GroupMembership.id,
        )
    )

    return [
        (membership, first_name, last_name)
        for membership, first_name, last_name
        in db.execute(statement).all()
    ]
