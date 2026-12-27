from uuid import UUID

from sqlalchemy import select, text

from app.database.models import (
    Trip,
    TripParticipant,
)

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


def test_api_database_isolation(integration_db):

    database = integration_db.scalar(
        text("SELECT current_database()")
    )

    assert database == "golftrip_test"


def test_api_health(trip_api_client):

    response = trip_api_client.get(
        "/api/health"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_missing_authentication(trip_api_client):

    response = trip_api_client.get(
        "/api/trips"
    )

    assert response.status_code == 401


def test_valid_authentication(
    trip_api_client,
    auth_headers,
    test_users,
):

    response = trip_api_client.get(
        "/api/trips",
        headers=auth_headers(
            test_users.organizer.id
        ),
    )

    assert response.status_code == 200
    assert "items" in response.json()
    assert "total" in response.json()


def test_invalid_authentication(trip_api_client):

    response = trip_api_client.get(
        "/api/trips",
        headers={
            "Authorization": "Bearer invalid-token"
        },
    )

    assert response.status_code == 401


def test_api_trip_creation(
    api_trip,
    test_users,
    test_group,
):

    assert api_trip["name"] == (
        "API Integration Golf Trip"
    )

    assert api_trip["group_id"] == str(
        test_group.id
    )

    assert api_trip["created_by"] == str(
        test_users.organizer.id
    )

    assert api_trip["status"] == "draft"
    assert api_trip["capacity"] == 2
    assert api_trip["currency"] == "USD"
    assert api_trip["is_active"] is True


def test_api_trip_database_persistence(
    integration_db,
    api_trip,
):

    trip = integration_db.get(
        Trip,
        UUID(api_trip["id"]),
    )

    assert trip is not None
    assert trip.name == api_trip["name"]
    assert trip.status == "draft"


def test_api_trip_organizer_assignment(
    integration_db,
    api_trip,
    test_users,
):

    participant = integration_db.scalar(
        select(TripParticipant).where(
            TripParticipant.trip_id
            == UUID(api_trip["id"]),

            TripParticipant.user_id
            == test_users.organizer.id,
        )
    )

    assert participant is not None
    assert participant.role == "organizer"
    assert participant.rsvp_status == "confirmed"
    assert participant.is_active is True


def test_api_trip_retrieval(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        f"/api/trips/{api_trip['id']}",
        headers=auth_headers(
            test_users.organizer.id
        ),
    )

    assert response.status_code == 200
    assert response.json()["id"] == api_trip["id"]


def test_api_trip_outsider_access_denied(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        f"/api/trips/{api_trip['id']}",
        headers=auth_headers(
            test_users.outsider.id
        ),
    )

    assert response.status_code == 403


def test_api_trip_list(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        "/api/trips",
        headers=auth_headers(
            test_users.organizer.id
        ),
    )

    assert response.status_code == 200

    result = response.json()

    assert result["total"] == 1

    assert any(
        item["id"] == api_trip["id"]
        for item in result["items"]
    )


def test_api_trip_validation(
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
):

    payload = {
        **trip_api_payload,
        "capacity": 0,
    }

    response = trip_api_client.post(
        "/api/trips",
        headers=auth_headers(
            test_users.organizer.id
        ),
        json=payload,
    )

    assert response.status_code == 422

    assert response.json()["detail"] == "Request validation failed."
    assert [e["field"] for e in response.json()["errors"]] == ["capacity"]
