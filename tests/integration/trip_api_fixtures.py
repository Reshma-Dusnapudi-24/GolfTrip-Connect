from uuid import UUID

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import text

from app.main import app
from app.core.security import create_access_token
from app.database.session import get_db


@pytest.fixture
def trip_api_client(integration_db):

    database_name = integration_db.scalar(
        text("SELECT current_database()")
    )

    assert database_name == "golftrip_test", (
        "Unsafe database configuration"
    )

    original_overrides = dict(
        app.dependency_overrides
    )

    def override_get_db():
        try:
            yield integration_db
        except Exception:
            integration_db.rollback()
            raise

    app.dependency_overrides[get_db] = (
        override_get_db
    )

    try:

        with TestClient(app) as client:

            yield client

    finally:

        app.dependency_overrides.clear()

        app.dependency_overrides.update(
            original_overrides
        )


@pytest.fixture
def auth_headers():

    def generate(user_id):

        token = create_access_token(
            UUID(str(user_id))
        )

        return {
            "Authorization": f"Bearer {token}"
        }

    return generate


@pytest.fixture
def trip_api_payload(test_group):

    return {
        "group_id": str(test_group.id),
        "name": "API Integration Golf Trip",
        "description": "Synthetic API testing trip",
        "destination": "Hyderabad",
        "start_date": "2027-03-10",
        "end_date": "2027-03-12",
        "capacity": 2,
        "currency": "USD",
    }


@pytest.fixture
def api_trip(
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
):

    response = trip_api_client.post(
        "/api/trips",
        headers=auth_headers(
            test_users.organizer.id
        ),
        json=trip_api_payload,
    )

    assert response.status_code == 201, (
        response.text
    )

    return response.json()
