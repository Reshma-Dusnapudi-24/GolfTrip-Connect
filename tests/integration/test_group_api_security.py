from uuid import UUID, uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app
from app.core.security import create_access_token
from app.database.session import SessionLocal
from app.modules.groups.models import Group
from app.modules.authorization.models import GroupMembership


ORGANIZER = UUID("805430e5-5774-45e5-9534-fce5215c141b")
CO_ORGANIZER = UUID("a320119a-5678-4e08-9fbf-652e7e4d476e")
PLAYER = UUID("727706b1-df59-409c-b254-51274a86b6ba")


def auth(user_id):
    return {
        "Authorization": f"Bearer {create_access_token(user_id)}"
    }


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def group(client):

    response = client.post(
        "/api/groups",
        headers=auth(ORGANIZER),
        json={
            "name": f"RBAC API Test {uuid4().hex}",
            "description": "Temporary security test group",
        },
    )

    assert response.status_code == 201, response.text

    group_id = response.json()["id"]
    url = f"/api/groups/{group_id}"

    try:

        for user_id, role in [
            (CO_ORGANIZER, "co_organizer"),
            (PLAYER, "player"),
        ]:

            response = client.post(
                f"{url}/members",
                headers=auth(ORGANIZER),
                json={
                    "user_id": str(user_id),
                    "role": role,
                },
            )

            assert response.status_code == 201, response.text

        yield url

    finally:

        with SessionLocal() as db:

            db.execute(
                delete(GroupMembership).where(
                    GroupMembership.group_id == UUID(group_id)
                )
            )

            db.execute(
                delete(Group).where(
                    Group.id == UUID(group_id)
                )
            )

            db.commit()


def test_organizer_can_view_members(client, group):

    response = client.get(
        f"{group}/members",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 3


def test_player_can_view_members(client, group):

    response = client.get(
        f"{group}/members",
        headers=auth(PLAYER),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 3


def test_player_cannot_update_group(client, group):

    response = client.patch(
        group,
        headers=auth(PLAYER),
        json={"name": "Unauthorized update"},
    )

    assert response.status_code == 403


def test_player_cannot_add_members(client, group):

    response = client.post(
        f"{group}/members",
        headers=auth(PLAYER),
        json={
            "user_id": str(uuid4()),
            "role": "player",
        },
    )

    assert response.status_code == 403


def test_player_cannot_promote_self(client, group):

    response = client.patch(
        f"{group}/members/{PLAYER}",
        headers=auth(PLAYER),
        json={"role": "organizer"},
    )

    assert response.status_code == 403


def test_player_cannot_remove_member(client, group):

    response = client.delete(
        f"{group}/members/{CO_ORGANIZER}",
        headers=auth(PLAYER),
    )

    assert response.status_code == 403


def test_coorganizer_cannot_change_roles(client, group):

    response = client.patch(
        f"{group}/members/{PLAYER}",
        headers=auth(CO_ORGANIZER),
        json={"role": "organizer"},
    )

    assert response.status_code == 403


def test_coorganizer_cannot_update_group(client, group):

    response = client.patch(
        group,
        headers=auth(CO_ORGANIZER),
        json={"name": "Unauthorized update"},
    )

    assert response.status_code == 403


def test_duplicate_membership_rejected(client, group):

    response = client.post(
        f"{group}/members",
        headers=auth(ORGANIZER),
        json={
            "user_id": str(PLAYER),
            "role": "player",
        },
    )

    assert response.status_code == 409


def test_last_organizer_cannot_be_removed(client, group):

    response = client.delete(
        f"{group}/members/{ORGANIZER}",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 409


def test_last_organizer_cannot_be_demoted(client, group):

    response = client.patch(
        f"{group}/members/{ORGANIZER}",
        headers=auth(ORGANIZER),
        json={"role": "player"},
    )

    assert response.status_code == 409


def test_removed_member_cannot_access_group(client, group):

    response = client.delete(
        f"{group}/members/{PLAYER}",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    response = client.get(
        group,
        headers=auth(PLAYER),
    )

    assert response.status_code == 403


def test_missing_token_rejected(client, group):

    response = client.get(f"{group}/members")

    assert response.status_code == 401


def test_invalid_token_rejected(client, group):

    response = client.get(
        f"{group}/members",
        headers={
            "Authorization": "Bearer invalid-token"
        },
    )

    assert response.status_code == 401


def test_inactive_group_access_rejected(client, group):

    response = client.delete(
        group,
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 200
    assert response.json()["is_active"] is False

    response = client.get(
        f"{group}/members",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 403


def test_cross_group_access_rejected(client, group):

    response = client.post(
        "/api/groups",
        headers=auth(ORGANIZER),
        json={"name": f"Private Test Group {uuid4().hex}"},
    )

    assert response.status_code == 201

    private_id = UUID(response.json()["id"])

    try:

        response = client.get(
            f"/api/groups/{private_id}",
            headers=auth(PLAYER),
        )

        assert response.status_code == 403

        response = client.get(
            f"/api/groups/{private_id}/members",
            headers=auth(PLAYER),
        )

        assert response.status_code == 403

    finally:

        with SessionLocal() as db:

            db.execute(
                delete(GroupMembership).where(
                    GroupMembership.group_id == private_id
                )
            )

            db.execute(
                delete(Group).where(
                    Group.id == private_id
                )
            )

            db.commit()


from concurrent.futures import ThreadPoolExecutor
from threading import Barrier


def run_concurrent(first, second):

    barrier = Barrier(2)

    def execute(operation):
        barrier.wait(timeout=10)
        return operation()

    with ThreadPoolExecutor(max_workers=2) as executor:

        future1 = executor.submit(execute, first)
        future2 = executor.submit(execute, second)

        return [
            future1.result(timeout=30),
            future2.result(timeout=30),
        ]


def promote_second_organizer(client, group):

    response = client.patch(
        f"{group}/members/{CO_ORGANIZER}",
        headers=auth(ORGANIZER),
        json={"role": "organizer"},
    )

    assert response.status_code == 200, response.text


def assert_one_organizer(client, group, user_id):

    response = client.get(
        f"{group}/members",
        headers=auth(user_id),
    )

    assert response.status_code == 200

    organizers = [
        member
        for member in response.json()["items"]
        if member["role"] == "organizer"
        and member["is_active"]
    ]

    assert len(organizers) == 1


def test_concurrent_duplicate_member_add(client, group):

    response = client.delete(
        f"{group}/members/{PLAYER}",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 200

    def add_player():

        return client.post(
            f"{group}/members",
            headers=auth(ORGANIZER),
            json={
                "user_id": str(PLAYER),
                "role": "player",
            },
        )

    responses = run_concurrent(
        add_player,
        add_player,
    )

    statuses = sorted(
        response.status_code
        for response in responses
    )

    assert statuses == [201, 409]

    response = client.get(
        f"{group}/members",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 3

    players = [
        member
        for member in response.json()["items"]
        if member["user_id"] == str(PLAYER)
    ]

    assert len(players) == 1


def test_concurrent_organizer_self_removal(client, group):

    promote_second_organizer(client, group)

    responses = run_concurrent(
        lambda: client.delete(
            f"{group}/members/{ORGANIZER}",
            headers=auth(ORGANIZER),
        ),
        lambda: client.delete(
            f"{group}/members/{CO_ORGANIZER}",
            headers=auth(CO_ORGANIZER),
        ),
    )

    statuses = sorted(
        response.status_code
        for response in responses
    )

    assert statuses == [200, 409]

    assert_one_organizer(client, group, PLAYER)


def test_concurrent_organizer_self_demotion(client, group):

    promote_second_organizer(client, group)

    responses = run_concurrent(
        lambda: client.patch(
            f"{group}/members/{ORGANIZER}",
            headers=auth(ORGANIZER),
            json={"role": "player"},
        ),
        lambda: client.patch(
            f"{group}/members/{CO_ORGANIZER}",
            headers=auth(CO_ORGANIZER),
            json={"role": "player"},
        ),
    )

    statuses = sorted(
        response.status_code
        for response in responses
    )

    assert statuses == [200, 409]

    assert_one_organizer(client, group, PLAYER)


def test_concurrent_cross_organizer_removal(client, group):

    promote_second_organizer(client, group)

    responses = run_concurrent(
        lambda: client.delete(
            f"{group}/members/{CO_ORGANIZER}",
            headers=auth(ORGANIZER),
        ),
        lambda: client.delete(
            f"{group}/members/{ORGANIZER}",
            headers=auth(CO_ORGANIZER),
        ),
    )

    statuses = sorted(
        response.status_code
        for response in responses
    )

    assert statuses == [200, 403]

    assert_one_organizer(client, group, PLAYER)


def test_concurrent_group_update_and_organizer_demotion(
    client, group
):

    promote_second_organizer(client, group)

    responses = run_concurrent(
        lambda: client.patch(
            group,
            headers=auth(ORGANIZER),
            json={"name": "Updated Golf Group"},
        ),
        lambda: client.patch(
            f"{group}/members/{ORGANIZER}",
            headers=auth(CO_ORGANIZER),
            json={"role": "player"},
        ),
    )

    update_response, demotion_response = responses

    assert demotion_response.status_code == 200
    assert update_response.status_code in (200, 403)

    response = client.get(
        group,
        headers=auth(CO_ORGANIZER),
    )

    assert response.status_code == 200

    if update_response.status_code == 200:
        assert response.json()["name"] == "Updated Golf Group"
    else:
        assert response.json()["name"].startswith("RBAC API Test")

    response = client.patch(
        group,
        headers=auth(ORGANIZER),
        json={"name": "Unauthorized update"},
    )

    assert response.status_code == 403

    assert_one_organizer(client, group, PLAYER)


def test_concurrent_group_deactivation_and_member_add(
    client, group
):

    response = client.delete(
        f"{group}/members/{PLAYER}",
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 200

    responses = run_concurrent(
        lambda: client.delete(
            group,
            headers=auth(ORGANIZER),
        ),
        lambda: client.post(
            f"{group}/members",
            headers=auth(ORGANIZER),
            json={
                "user_id": str(PLAYER),
                "role": "player",
            },
        ),
    )

    deactivate_response, add_response = responses

    assert deactivate_response.status_code == 200
    assert deactivate_response.json()["is_active"] is False
    assert add_response.status_code in (201, 403)

    response = client.get(
        group,
        headers=auth(ORGANIZER),
    )

    assert response.status_code == 403

    response = client.post(
        f"{group}/members",
        headers=auth(ORGANIZER),
        json={
            "user_id": str(PLAYER),
            "role": "player",
        },
    )

    assert response.status_code == 403

    with SessionLocal() as db:

        group_id = UUID(group.rsplit("/", 1)[-1])

        stored_group = db.get(Group, group_id)

        assert stored_group.is_active is False

        from sqlalchemy import select

        membership = db.scalar(
            select(GroupMembership).where(
                GroupMembership.group_id == group_id,
                GroupMembership.user_id == PLAYER,
            )
        )

        assert membership is not None
        assert membership.is_active == (
            add_response.status_code == 201
        )


def test_concurrent_group_update_and_deactivation(
    client, group
):

    responses = run_concurrent(
        lambda: client.patch(
            group,
            headers=auth(ORGANIZER),
            json={"name": "Concurrent Group Update"},
        ),
        lambda: client.delete(
            group,
            headers=auth(ORGANIZER),
        ),
    )

    update_response, deactivate_response = responses

    assert deactivate_response.status_code == 200
    assert update_response.status_code in (200, 403)

    with SessionLocal() as db:

        group_id = UUID(group.rsplit("/", 1)[-1])

        stored_group = db.get(Group, group_id)

        assert stored_group.is_active is False

        if update_response.status_code == 200:
            assert stored_group.name == "Concurrent Group Update"
        else:
            assert stored_group.name.startswith("RBAC API Test")

    response = client.patch(
        group,
        headers=auth(ORGANIZER),
        json={"name": "Invalid inactive group update"},
    )

    assert response.status_code == 403
