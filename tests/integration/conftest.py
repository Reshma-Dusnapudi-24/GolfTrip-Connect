from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from alembic.script import ScriptDirectory

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

from app.database.models import (
    User,
    Group,
    GroupMembership,
)


TEST_DATABASE = "golftrip_test"

BACKEND = Path(__file__).resolve().parents[2] / "backend"

# Accounts the older group tests address by fixed ID.
FIXED_USERS = {
    "805430e5-5774-45e5-9534-fce5215c141b": "organizer",
    "a320119a-5678-4e08-9fbf-652e7e4d476e": "coorganizer",
    "727706b1-df59-409c-b254-51274a86b6ba": "player",
}


@pytest.fixture(scope="session", autouse=True)
def fixed_users(integration_engine):

    with integration_engine.begin() as connection:

        for user_id, name in FIXED_USERS.items():

            connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, "
                    "first_name, last_name) VALUES (:id, :email, "
                    "'TEST_ONLY_NOT_A_VALID_HASH', :name, 'Test') "
                    "ON CONFLICT DO NOTHING"
                ),
                {
                    "id": UUID(user_id),
                    "email": f"{name}@example.com",
                    "name": name,
                },
            )


@pytest.fixture(scope="session")
def integration_engine():

    application_url = make_url(
        settings.database_url
    )

    test_url = application_url.set(
        database=TEST_DATABASE
    )

    if test_url.database != TEST_DATABASE:
        raise RuntimeError(
            "Unsafe integration database configuration"
        )

    engine = create_engine(
        test_url,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={"connect_timeout": 5},
    )

    try:

        with engine.connect() as connection:

            actual_database = connection.scalar(
                text("SELECT current_database()")
            )

            if actual_database != TEST_DATABASE:
                raise RuntimeError(
                    "Integration tests must use the test database"
                )

            revision = connection.scalar(
                text(
                    "SELECT version_num "
                    "FROM alembic_version"
                )
            )

            assert revision == ScriptDirectory(
                str(BACKEND / "alembic")
            ).get_current_head(), "Run: python scripts/dev.py migrate"

        yield engine

    finally:

        engine.dispose()


@pytest.fixture
def integration_db(integration_engine):

    connection = integration_engine.connect()

    transaction = connection.begin()

    Session = sessionmaker(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    db = Session()

    try:

        yield db

    finally:

        db.close()

        if transaction.is_active:
            transaction.rollback()

        connection.close()


@pytest.fixture
def test_users(integration_db):

    suffix = uuid4().hex

    users = {}

    definitions = [
        ("organizer", True, True),
        ("co_organizer", True, True),
        ("player_a", True, True),
        ("player_b", True, True),
        ("guest", True, True),
        ("spectator", True, True),
        ("outsider", True, False),
        ("inactive", False, False),
    ]

    for name, active, verified in definitions:

        user = User(
            email=f"{name}-{suffix}@example.com",
            password_hash="integration-test-not-for-login",
            first_name=name,
            last_name="IntegrationTest",
            time_zone="UTC",
            is_active=active,
            is_email_verified=verified,
        )

        integration_db.add(user)

        users[name] = user

    integration_db.flush()

    integration_db.commit()

    return SimpleNamespace(**users)


@pytest.fixture
def test_group(integration_db, test_users):

    group = Group(
        name=f"Integration Golf Group {uuid4().hex}",
        description="Synthetic integration test group",
        created_by=test_users.organizer.id,
        is_active=True,
    )

    integration_db.add(group)

    integration_db.flush()

    memberships = [
        (test_users.organizer.id, "organizer"),
        (test_users.co_organizer.id, "co_organizer"),
        (test_users.player_a.id, "player"),
        (test_users.player_b.id, "player"),
    ]

    for user_id, role in memberships:

        membership = GroupMembership(
            group_id=group.id,
            user_id=user_id,
            role=role,
            is_active=True,
        )

        integration_db.add(membership)

    integration_db.commit()

    return group
