from uuid import uuid4

import pytest

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


BASE = "/api/trips"

TRIP_ID = str(uuid4())
PARTICIPANT_ID = str(uuid4())
INVITATION_ID = str(uuid4())


ENDPOINTS = [
    ("POST", BASE),
    ("GET", BASE),
    ("POST", f"{BASE}/invitations/view"),
    ("POST", f"{BASE}/invitations/redeem"),
    ("GET", f"{BASE}/{TRIP_ID}"),
    ("PATCH", f"{BASE}/{TRIP_ID}"),
    ("PATCH", f"{BASE}/{TRIP_ID}/status"),
    ("POST", f"{BASE}/{TRIP_ID}/cancel"),
    ("POST", f"{BASE}/{TRIP_ID}/participants"),
    ("GET", f"{BASE}/{TRIP_ID}/participants"),
    (
        "GET",
        f"{BASE}/{TRIP_ID}/participants/{PARTICIPANT_ID}",
    ),
    (
        "PATCH",
        f"{BASE}/{TRIP_ID}/participants/{PARTICIPANT_ID}/role",
    ),
    (
        "DELETE",
        f"{BASE}/{TRIP_ID}/participants/{PARTICIPANT_ID}",
    ),
    (
        "POST",
        f"{BASE}/{TRIP_ID}/participants/{PARTICIPANT_ID}/reactivate",
    ),
    ("POST", f"{BASE}/{TRIP_ID}/invitations"),
    ("GET", f"{BASE}/{TRIP_ID}/invitations"),
    (
        "DELETE",
        f"{BASE}/{TRIP_ID}/invitations/{INVITATION_ID}",
    ),
    ("GET", f"{BASE}/{TRIP_ID}/rsvp"),
    ("PATCH", f"{BASE}/{TRIP_ID}/rsvp"),
    ("GET", f"{BASE}/{TRIP_ID}/rsvp/history"),
    ("GET", f"{BASE}/{TRIP_ID}/rsvp/summary"),
]


@pytest.mark.parametrize(
    "method,path",
    ENDPOINTS,
)
def test_endpoint_requires_authentication(
    trip_api_client,
    method,
    path,
):

    response = trip_api_client.request(
        method,
        path,
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "method,path",
    ENDPOINTS,
)
def test_endpoint_rejects_invalid_token(
    trip_api_client,
    method,
    path,
):

    response = trip_api_client.request(
        method,
        path,
        headers={
            "Authorization": "Bearer invalid-token"
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "authorization",
    [
        "",
        "Bearer",
        "Bearer ",
        "Basic dGVzdDp0ZXN0",
        "Token invalid-token",
        "Bearer abc",
        "Bearer abc.def",
        "Bearer abc.def.ghi",
    ],
)
def test_malformed_authorization_header(
    trip_api_client,
    authorization,
):

    response = trip_api_client.get(
        BASE,
        headers={
            "Authorization": authorization
        },
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "role",
    [
        "organizer",
        "co_organizer",
        "player_a",
        "player_b",
        "guest",
        "spectator",
        "outsider",
    ],
)
def test_active_user_token_accepted(
    trip_api_client,
    auth_headers,
    test_users,
    role,
):

    user = getattr(
        test_users,
        role,
    )

    response = trip_api_client.get(
        BASE,
        headers=auth_headers(user.id),
    )

    assert response.status_code == 200


def test_inactive_user_token_rejected(
    trip_api_client,
    auth_headers,
    test_users,
):

    response = trip_api_client.get(
        BASE,
        headers=auth_headers(
            test_users.inactive.id
        ),
    )

    assert response.status_code == 401


def test_unknown_user_token_rejected(
    trip_api_client,
    auth_headers,
):

    response = trip_api_client.get(
        BASE,
        headers=auth_headers(uuid4()),
    )

    assert response.status_code == 401


def test_tampered_signature_rejected(
    trip_api_client,
    auth_headers,
    test_users,
):

    headers = auth_headers(
        test_users.organizer.id
    )

    token = headers[
        "Authorization"
    ].split(" ", 1)[1]

    header, payload, signature = token.split(".")

    replacement = (
        "A" if signature[0] != "A" else "B"
    )

    tampered_signature = (
        replacement + signature[1:]
    )

    tampered_token = (
        f"{header}.{payload}.{tampered_signature}"
    )

    response = trip_api_client.get(
        BASE,
        headers={
            "Authorization": (
                f"Bearer {tampered_token}"
            )
        },
    )

    assert response.status_code == 401


def test_tampered_payload_rejected(
    trip_api_client,
    auth_headers,
    test_users,
):

    headers = auth_headers(
        test_users.organizer.id
    )

    token = headers[
        "Authorization"
    ].split(" ", 1)[1]

    header, payload, signature = token.split(".")

    replacement = (
        "A" if payload[0] != "A" else "B"
    )

    tampered_payload = (
        replacement + payload[1:]
    )

    tampered_token = (
        f"{header}.{tampered_payload}.{signature}"
    )

    response = trip_api_client.get(
        BASE,
        headers={
            "Authorization": (
                f"Bearer {tampered_token}"
            )
        },
    )

    assert response.status_code == 401


def test_outsider_cannot_access_private_trip(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        f"{BASE}/{api_trip['id']}",
        headers=auth_headers(
            test_users.outsider.id
        ),
    )

    assert response.status_code == 403


def test_actor_identity_cannot_be_overridden(
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
):

    payload = {
        **trip_api_payload,
        "created_by": str(
            test_users.outsider.id
        ),
    }

    response = trip_api_client.post(
        BASE,
        headers=auth_headers(
            test_users.organizer.id
        ),
        json=payload,
    )

    assert response.status_code == 422


def test_token_not_exposed_in_error_response(
    trip_api_client,
):

    invalid_token = "synthetic-private-token-12345"

    response = trip_api_client.get(
        BASE,
        headers={
            "Authorization": (
                f"Bearer {invalid_token}"
            )
        },
    )

    assert response.status_code == 401
    assert invalid_token not in response.text
