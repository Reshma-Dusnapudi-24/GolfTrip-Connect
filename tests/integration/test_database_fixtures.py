from sqlalchemy import select, func, text

from app.database.models import (
    User,
    Group,
    GroupMembership,
)

SYNTHETIC = User.last_name == "IntegrationTest"


def test_database_is_isolated(integration_db):

    database = integration_db.scalar(
        text("SELECT current_database()")
    )

    assert database == "golftrip_test"


def test_database_migration_revision(integration_db):

    # The integration engine fixture verifies this is the current head.
    assert integration_db.scalar(
        text("SELECT count(*) FROM alembic_version")
    ) == 1


def test_synthetic_users_created(
    integration_db,
    test_users,
):

    count = integration_db.scalar(
        select(func.count()).select_from(User).where(SYNTHETIC)
    )

    assert count == 8


def test_organizer_is_active(test_users):

    assert test_users.organizer.is_active is True


def test_inactive_user_fixture(test_users):

    assert test_users.inactive.is_active is False


def test_verified_email_fixture(test_users):

    assert test_users.guest.is_email_verified is True


def test_unverified_email_fixture(test_users):

    assert test_users.outsider.is_email_verified is False


def test_group_created(
    integration_db,
    test_group,
):

    group = integration_db.get(
        Group,
        test_group.id,
    )

    assert group is not None

    assert group.is_active is True


def test_group_organizer_membership(
    integration_db,
    test_group,
    test_users,
):

    membership = integration_db.scalar(
        select(GroupMembership).where(
            GroupMembership.group_id == test_group.id,
            GroupMembership.user_id
            == test_users.organizer.id,
        )
    )

    assert membership is not None

    assert membership.role == "organizer"

    assert membership.is_active is True


def test_group_membership_count(
    integration_db,
    test_group,
):

    count = integration_db.scalar(
        select(func.count())
        .select_from(GroupMembership)
        .where(
            GroupMembership.group_id == test_group.id
        )
    )

    assert count == 4


def test_outsider_has_no_membership(
    integration_db,
    test_group,
    test_users,
):

    membership = integration_db.scalar(
        select(GroupMembership).where(
            GroupMembership.group_id == test_group.id,
            GroupMembership.user_id
            == test_users.outsider.id,
        )
    )

    assert membership is None


def test_fixture_transaction_cleanup(integration_db):

    # Nothing from earlier tests survives their rolled-back transactions.
    assert integration_db.scalar(
        select(func.count()).select_from(User).where(SYNTHETIC)
    ) == 0
    assert integration_db.scalar(
        select(func.count()).select_from(Group).where(
            Group.description == "Synthetic integration test group"
        )
    ) == 0
