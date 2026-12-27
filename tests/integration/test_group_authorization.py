from uuid import uuid4

import pytest

from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database.session import SessionLocal

import app.database.models

from app.modules.identity.models import User
from app.modules.groups.models import Group
from app.modules.authorization.models import GroupMembership

from app.modules.authorization.enums import Role
from app.modules.authorization.permissions import Permission

from app.modules.authorization.service import (
    has_group_permission,
    require_group_permission,
)


@pytest.fixture
def db():

    session = SessionLocal()

    try:
        database = session.execute(
            text("SELECT current_database()")
        ).scalar_one()

        assert database == "golftrip_test"

        yield session

    finally:
        session.rollback()
        session.close()


def create_user(db, name):

    user = User(
        email=f"{name.lower()}-{uuid4().hex}@example.com",
        password_hash="TEST_ONLY_NOT_A_VALID_HASH",
        first_name=name,
        last_name="Test",
        time_zone="UTC",
        is_active=True,
        is_email_verified=False,
    )

    db.add(user)
    db.flush()

    return user


def create_group(db, name, creator):

    group = Group(
        name=name,
        description="Temporary integration test group",
        created_by=creator.id,
        is_active=True,
    )

    db.add(group)
    db.flush()

    return group


def create_membership(db, group, user, role):

    membership = GroupMembership(
        group_id=group.id,
        user_id=user.id,
        role=role.value,
        is_active=True,
    )

    db.add(membership)
    db.flush()

    return membership


@pytest.fixture
def records(db):

    organizer = create_user(db, "Organizer")
    player = create_user(db, "Player")
    outsider = create_user(db, "Outsider")

    group_a = create_group(
        db, "Integration Group A", organizer
    )

    group_b = create_group(
        db, "Integration Group B", outsider
    )

    organizer_membership = create_membership(
        db, group_a, organizer, Role.ORGANIZER
    )

    player_membership = create_membership(
        db, group_a, player, Role.PLAYER
    )

    create_membership(
        db, group_b, outsider, Role.ORGANIZER
    )

    return {
        "organizer": organizer,
        "player": player,
        "outsider": outsider,
        "group_a": group_a,
        "group_b": group_b,
        "organizer_membership": organizer_membership,
        "player_membership": player_membership,
    }


def test_auth_001_organizer_views_own_group(db, records):

    assert has_group_permission(
        db,
        records["organizer"].id,
        records["group_a"].id,
        Permission.GROUP_VIEW,
    )


def test_auth_002_organizer_updates_own_group(db, records):

    assert has_group_permission(
        db,
        records["organizer"].id,
        records["group_a"].id,
        Permission.GROUP_UPDATE,
    )


def test_auth_003_organizer_creates_trip(db, records):

    assert has_group_permission(
        db,
        records["organizer"].id,
        records["group_a"].id,
        Permission.TRIP_CREATE,
    )


def test_auth_004_player_views_own_group(db, records):

    assert has_group_permission(
        db,
        records["player"].id,
        records["group_a"].id,
        Permission.GROUP_VIEW,
    )


def test_auth_005_player_cannot_update_group(db, records):

    assert not has_group_permission(
        db,
        records["player"].id,
        records["group_a"].id,
        Permission.GROUP_UPDATE,
    )


def test_auth_006_player_cannot_manage_members(db, records):

    assert not has_group_permission(
        db,
        records["player"].id,
        records["group_a"].id,
        Permission.GROUP_MANAGE_MEMBERS,
    )


def test_auth_007_cross_group_access_denied(db, records):

    assert not has_group_permission(
        db,
        records["organizer"].id,
        records["group_b"].id,
        Permission.GROUP_VIEW,
    )


def test_auth_008_inactive_membership_denied(db, records):

    records["player_membership"].is_active = False
    db.flush()

    assert not has_group_permission(
        db,
        records["player"].id,
        records["group_a"].id,
        Permission.GROUP_VIEW,
    )


def test_auth_009_inactive_group_denied(db, records):

    records["group_a"].is_active = False
    db.flush()

    assert not has_group_permission(
        db,
        records["organizer"].id,
        records["group_a"].id,
        Permission.GROUP_VIEW,
    )


def test_auth_010_inactive_user_denied(db, records):

    records["organizer"].is_active = False
    db.flush()

    assert not has_group_permission(
        db,
        records["organizer"].id,
        records["group_a"].id,
        Permission.GROUP_VIEW,
    )


def test_auth_011_nonexistent_group_denied(db, records):

    assert not has_group_permission(
        db,
        records["organizer"].id,
        uuid4(),
        Permission.GROUP_VIEW,
    )


def test_auth_012_forbidden_exception(db, records):

    with pytest.raises(HTTPException) as error:

        require_group_permission(
            db,
            records["player"].id,
            records["group_a"].id,
            Permission.GROUP_MANAGE_MEMBERS,
        )

    assert error.value.status_code == 403


def test_db_001_duplicate_membership_rejected(db, records):

    with pytest.raises(IntegrityError) as error:

        with db.begin_nested():

            create_membership(
                db,
                records["group_a"],
                records["player"],
                Role.PLAYER,
            )

    assert error.value.orig.sqlstate == "23505"


def test_db_002_invalid_role_rejected(db, records):

    with pytest.raises(IntegrityError) as error:

        with db.begin_nested():

            membership = GroupMembership(
                group_id=records["group_a"].id,
                user_id=records["outsider"].id,
                role="invalid_role",
                is_active=True,
            )

            db.add(membership)
            db.flush()

    assert error.value.orig.sqlstate == "23514"


def test_db_003_nonexistent_group_rejected(db, records):

    with pytest.raises(IntegrityError) as error:

        with db.begin_nested():

            membership = GroupMembership(
                group_id=uuid4(),
                user_id=records["player"].id,
                role=Role.PLAYER.value,
                is_active=True,
            )

            db.add(membership)
            db.flush()

    assert error.value.orig.sqlstate == "23503"


def test_db_004_nonexistent_user_rejected(db, records):

    with pytest.raises(IntegrityError) as error:

        with db.begin_nested():

            membership = GroupMembership(
                group_id=records["group_a"].id,
                user_id=uuid4(),
                role=Role.PLAYER.value,
                is_active=True,
            )

            db.add(membership)
            db.flush()

    assert error.value.orig.sqlstate == "23503"


def test_db_005_empty_group_name_rejected(db, records):

    with pytest.raises(IntegrityError) as error:

        with db.begin_nested():

            create_group(
                db,
                "   ",
                records["organizer"],
            )

    assert error.value.orig.sqlstate == "23514"
