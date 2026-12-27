from uuid import UUID, uuid4

from sqlalchemy import delete

from test_group_api_security import (
    client,
    auth,
    ORGANIZER,
    CO_ORGANIZER,
    PLAYER,
    SessionLocal,
    Group,
    GroupMembership,
)


def test_complete_group_lifecycle(client):

    headers = auth(ORGANIZER)
    name = f"Functional Golf Group {uuid4().hex}"

    response = client.post(
        "/api/groups",
        headers=headers,
        json={
            "name": name,
            "description": "Golf trip planning community",
        },
    )

    assert response.status_code == 201, response.text

    group_id = UUID(response.json()["id"])
    url = f"/api/groups/{group_id}"

    try:

        assert response.json()["name"] == name
        assert response.json()["created_by"] == str(ORGANIZER)
        assert response.json()["is_active"] is True

        print("PASS FT01: Group created")

        response = client.get(
            f"{url}/members",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["total"] == 1

        member = response.json()["items"][0]

        assert member["role"] == "organizer"
        assert member["user_id"] == str(ORGANIZER)

        print("PASS FT02: Organizer automatically assigned")

        response = client.get(
            "/api/groups",
            headers=headers,
        )

        assert response.status_code == 200

        assert any(
            item["id"] == str(group_id)
            and item["role"] == "organizer"
            for item in response.json()["items"]
        )

        print("PASS FT03: Group appears in My Groups")

        response = client.get(
            url,
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["name"] == name

        print("PASS FT04: Group details retrieved")

        response = client.patch(
            url,
            headers=headers,
            json={
                "name": "Updated Functional Golf Group",
                "description": "Updated trip planning details",
            },
        )

        assert response.status_code == 200
        assert response.json()["name"] == (
            "Updated Functional Golf Group"
        )
        assert response.json()["description"] == (
            "Updated trip planning details"
        )

        print("PASS FT05: Group details updated")

        for user_id, role in [
            (CO_ORGANIZER, "co_organizer"),
            (PLAYER, "player"),
        ]:

            response = client.post(
                f"{url}/members",
                headers=headers,
                json={
                    "user_id": str(user_id),
                    "role": role,
                },
            )

            assert response.status_code == 201
            assert response.json()["role"] == role

        print("PASS FT06: Members added")

        response = client.get(
            f"{url}/members",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["total"] == 3

        print("PASS FT07: All three members retrieved")

        response = client.patch(
            f"{url}/members/{PLAYER}",
            headers=headers,
            json={"role": "co_organizer"},
        )

        assert response.status_code == 200
        assert response.json()["role"] == "co_organizer"

        print("PASS FT08: Member role updated")

        response = client.delete(
            f"{url}/members/{PLAYER}",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["is_active"] is False

        membership_id = response.json()["id"]

        response = client.get(
            f"{url}/members",
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["total"] == 2

        print("PASS FT09: Member removed")

        response = client.post(
            f"{url}/members",
            headers=headers,
            json={
                "user_id": str(PLAYER),
                "role": "player",
            },
        )

        assert response.status_code == 201
        assert response.json()["is_active"] is True
        assert response.json()["role"] == "player"
        assert response.json()["id"] == membership_id

        print("PASS FT10: Membership reactivated")

        response = client.post(
            "/api/groups",
            headers=headers,
            json={"name": "   "},
        )

        assert response.status_code == 422

        print("PASS FT11: Invalid group name rejected")

        response = client.post(
            f"{url}/members",
            headers=headers,
            json={
                "user_id": str(PLAYER),
                "role": "invalid_role",
            },
        )

        assert response.status_code == 422

        print("PASS FT12: Invalid role rejected")

        response = client.delete(
            url,
            headers=headers,
        )

        assert response.status_code == 200
        assert response.json()["is_active"] is False

        print("PASS FT13: Group deactivated")

        response = client.get(
            "/api/groups",
            headers=headers,
        )

        assert response.status_code == 200

        assert all(
            item["id"] != str(group_id)
            for item in response.json()["items"]
        )

        print("PASS FT14: Inactive group excluded")

        print("SUCCESS: All 14 functional checks passed")

    finally:

        with SessionLocal() as db:

            db.execute(
                delete(GroupMembership).where(
                    GroupMembership.group_id == group_id
                )
            )

            db.execute(
                delete(Group).where(
                    Group.id == group_id
                )
            )

            db.commit()

        print("PASS: Functional test data cleaned up")
