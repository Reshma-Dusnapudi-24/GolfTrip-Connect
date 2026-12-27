from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete

from app.main import app
from app.core.security import create_access_token
from app.database.session import SessionLocal
from app.modules.groups.models import Group
from app.modules.authorization.models import GroupMembership
from app.modules.identity.repository import get_user_by_email


def test_email_based_member_lifecycle():

    with SessionLocal() as db:
        organizer = get_user_by_email(db, "organizer@example.com")
        player = get_user_by_email(db, "player@example.com")
        coorganizer = get_user_by_email(db, "coorganizer@example.com")

        assert organizer and player and coorganizer

        organizer_id = organizer.id
        player_id = player.id

    organizer_headers = {
        "Authorization": f"Bearer {create_access_token(organizer_id)}"
    }

    player_headers = {
        "Authorization": f"Bearer {create_access_token(player_id)}"
    }

    group_id = None

    try:
        with TestClient(app) as client:

            response = client.post(
                "/api/groups",
                headers=organizer_headers,
                json={"name": f"Email Member Test {uuid4().hex}"},
            )

            assert response.status_code == 201, response.text

            group_id = response.json()["id"]
            url = f"/api/groups/{group_id}/members"

            response = client.post(
                url,
                headers=organizer_headers,
                json={
                    "email": "player@example.com",
                    "role": "player",
                },
            )

            assert response.status_code == 201, response.text
            assert response.json()["user_id"] == str(player_id)

            membership_id = response.json()["id"]

            print("PASS: Member added using email")

            response = client.post(
                url,
                headers=organizer_headers,
                json={"email": "PLAYER@example.com"},
            )

            assert response.status_code == 409, response.text
            print("PASS: Duplicate email membership rejected")

            response = client.post(
                url,
                headers=organizer_headers,
                json={"email": f"{uuid4()}@example.com"},
            )

            assert response.status_code == 404, response.text
            print("PASS: Unregistered email rejected")

            response = client.post(
                url,
                headers=player_headers,
                json={"email": "coorganizer@example.com"},
            )

            assert response.status_code == 403, response.text
            print("PASS: Unauthorized member addition rejected")

            response = client.post(
                url,
                headers=organizer_headers,
                json={
                    "email": "player@example.com",
                    "user_id": str(player_id),
                },
            )

            assert response.status_code == 422, response.text
            print("PASS: Multiple identifiers rejected")

            response = client.delete(
                f"{url}/{player_id}",
                headers=organizer_headers,
            )

            assert response.status_code == 200, response.text
            print("PASS: Member removed")

            response = client.post(
                url,
                headers=organizer_headers,
                json={"email": "player@example.com"},
            )

            assert response.status_code == 201, response.text
            assert response.json()["id"] == membership_id
            assert response.json()["is_active"] is True

            print("PASS: Existing membership reactivated")

            response = client.get(
                url,
                headers=organizer_headers,
            )

            assert response.status_code == 200, response.text
            assert response.json()["total"] == 2

            assert any(
                item["display_name"] == "player Test"
                for item in response.json()["items"]
            )

            print("PASS: Member display names verified")

    finally:
        if group_id is not None:
            from uuid import UUID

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

            print("PASS: Temporary test data cleaned up")
