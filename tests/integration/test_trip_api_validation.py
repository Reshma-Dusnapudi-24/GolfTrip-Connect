from uuid import uuid4, UUID

import pytest

from app.database.models import Trip

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


BASE = "/api/trips"


def check(response, expected):

    assert response.status_code == expected, (
        f"Expected {expected}, "
        f"received {response.status_code}: "
        f"{response.text}"
    )

    return response.json()


@pytest.fixture
def ctx(
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
    api_trip,
):

    return {
        "client": trip_api_client,
        "headers": auth_headers(
            test_users.organizer.id
        ),
        "payload": trip_api_payload,
        "trip": api_trip,
        "url": f"{BASE}/{api_trip['id']}",
        "users": test_users,
    }


INVALID_CREATE_CASES = [
    ("name", ""),
    ("name", "   "),
    ("name", "A" * 151),
    ("name", None),
    ("description", "A" * 5001),
    ("destination", "A" * 251),
    ("capacity", 0),
    ("capacity", -1),
    ("capacity", 2147483648),
    ("capacity", 1.5),
    ("capacity", True),
    ("capacity", "10"),
    ("currency", ""),
    ("currency", "US"),
    ("currency", "USDD"),
    ("currency", "123"),
    ("currency", "U$D"),
    ("currency", None),
    ("start_date", "invalid-date"),
    ("start_date", "2027-02-30"),
    ("end_date", "2027-03-01"),
    ("group_id", "invalid-uuid"),
    ("group_id", None),
]


@pytest.mark.parametrize(
    "field,value",
    INVALID_CREATE_CASES,
)
def test_invalid_trip_creation(ctx, field, value):

    payload = {
        **ctx["payload"],
        field: value,
    }

    response = ctx["client"].post(
        BASE,
        headers=ctx["headers"],
        json=payload,
    )

    result = check(response, 422)

    assert result["detail"] == (
        "Request validation failed."
    )


@pytest.mark.parametrize(
    "field",
    ["group_id", "name"],
)
def test_missing_required_trip_fields(ctx, field):

    payload = dict(ctx["payload"])

    payload.pop(field)

    response = ctx["client"].post(
        BASE,
        headers=ctx["headers"],
        json=payload,
    )

    check(response, 422)


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", "A"),
        ("name", "A" * 150),
        ("description", "A" * 5000),
        ("destination", "A" * 250),
        ("capacity", 1),
        ("capacity", 2147483647),
        ("capacity", None),
        ("currency", "usd"),
    ],
)
def test_valid_trip_creation_boundaries(
    ctx,
    field,
    value,
):

    payload = {
        **ctx["payload"],
        field: value,
    }

    response = ctx["client"].post(
        BASE,
        headers=ctx["headers"],
        json=payload,
    )

    result = check(response, 201)

    expected = (
        value.upper()
        if field == "currency"
        else value
    )

    assert result[field] == expected


@pytest.mark.parametrize(
    "field,value",
    [
        ("id", str(uuid4())),
        ("created_by", str(uuid4())),
        ("status", "confirmed"),
        ("is_active", False),
        ("unexpected_field", "unexpected"),
    ],
)
def test_trip_creation_rejects_protected_fields(
    ctx,
    field,
    value,
):

    response = ctx["client"].post(
        BASE,
        headers=ctx["headers"],
        json={
            **ctx["payload"],
            field: value,
        },
    )

    check(response, 422)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"name": None},
        {"name": ""},
        {"currency": None},
        {"capacity": 0},
        {"capacity": -1},
        {"group_id": str(uuid4())},
        {"created_by": str(uuid4())},
        {"is_active": False},
        {"status": "confirmed"},
        {"start_date": "2027-03-20"},
        {"end_date": "2027-03-01"},
    ],
)
def test_invalid_trip_update_preserves_data(
    ctx,
    integration_db,
    payload,
):

    response = ctx["client"].patch(
        ctx["url"],
        headers=ctx["headers"],
        json=payload,
    )

    check(response, 422)

    integration_db.expire_all()

    stored = integration_db.get(
        Trip,
        UUID(ctx["trip"]["id"]),
    )

    assert stored.name == ctx["trip"]["name"]
    assert stored.capacity == ctx["trip"]["capacity"]
    assert stored.status == "draft"
    assert stored.is_active is True

    assert str(stored.start_date) == (
        ctx["trip"]["start_date"]
    )

    assert str(stored.end_date) == (
        ctx["trip"]["end_date"]
    )


@pytest.mark.parametrize(
    "query",
    [
        "?limit=0",
        "?limit=-1",
        "?limit=101",
        "?limit=abc",
        "?offset=-1",
        "?offset=abc",
        "?limit=1.5",
    ],
)
def test_invalid_pagination(ctx, query):

    response = ctx["client"].get(
        f"{BASE}{query}",
        headers=ctx["headers"],
    )

    check(response, 422)


@pytest.mark.parametrize(
    "limit,offset,expected_items",
    [
        (1, 0, 1),
        (100, 0, 1),
        (20, 1, 0),
        (20, 100, 0),
    ],
)
def test_valid_pagination_boundaries(
    ctx,
    limit,
    offset,
    expected_items,
):

    response = ctx["client"].get(
        f"{BASE}?limit={limit}&offset={offset}",
        headers=ctx["headers"],
    )

    result = check(response, 200)

    assert result["total"] == 1
    assert result["limit"] == limit
    assert result["offset"] == offset

    assert len(result["items"]) == expected_items


@pytest.mark.parametrize(
    "path",
    [
        "/api/trips/invalid-uuid",
        "/api/trips/123",
        "/api/trips/not-a-trip",
    ],
)
def test_malformed_trip_identifier(ctx, path):

    response = ctx["client"].get(
        path,
        headers=ctx["headers"],
    )

    check(response, 422)


@pytest.mark.parametrize(
    "status",
    [
        "confirmed",
        "in_progress",
        "completed",
        "closed",
    ],
)
def test_invalid_draft_status_transition(
    ctx,
    status,
):

    response = ctx["client"].patch(
        f"{ctx['url']}/status",
        headers=ctx["headers"],
        json={"status": status},
    )

    check(response, 409)

    response = ctx["client"].get(
        ctx["url"],
        headers=ctx["headers"],
    )

    result = check(response, 200)

    assert result["status"] == "draft"


@pytest.mark.parametrize(
    "status",
    ["invalid", "", None],
)
def test_invalid_trip_status_value(ctx, status):

    response = ctx["client"].patch(
        f"{ctx['url']}/status",
        headers=ctx["headers"],
        json={"status": status},
    )

    check(response, 422)


@pytest.mark.parametrize(
    "hours",
    [0, -1, 169, 1.5, True, "72"],
)
def test_invalid_invitation_expiration(ctx, hours):

    response = ctx["client"].post(
        f"{ctx['url']}/invitations",
        headers=ctx["headers"],
        json={
            "invited_user_id": str(
                ctx["users"].guest.id
            ),
            "expires_in_hours": hours,
        },
    )

    check(response, 422)


@pytest.mark.parametrize(
    "hours",
    [1, 168],
)
def test_valid_invitation_expiration_boundaries(
    ctx,
    hours,
):

    response = ctx["client"].post(
        f"{ctx['url']}/invitations",
        headers=ctx["headers"],
        json={
            "invited_user_id": str(
                ctx["users"].guest.id
            ),
            "expires_in_hours": hours,
        },
    )

    result = check(response, 201)

    assert result["expires_at"]
    assert result["invitation_token"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"invited_email": ""},
        {"invited_email": "not-an-email"},
        {"invited_email": "A" * 321},
        {"invited_user_id": "invalid-uuid"},
        {
            "invited_user_id": str(uuid4()),
            "invited_email": "guest@example.com",
        },
    ],
)
def test_invalid_invitation_target(ctx, payload):

    response = ctx["client"].post(
        f"{ctx['url']}/invitations",
        headers=ctx["headers"],
        json=payload,
    )

    check(response, 422)


@pytest.mark.parametrize(
    "token",
    ["", "A" * 31, "A" * 513, None],
)
def test_invalid_invitation_token_length(
    ctx,
    token,
):

    response = ctx["client"].post(
        f"{BASE}/invitations/redeem",
        headers=ctx["headers"],
        json={"token": token},
    )

    check(response, 422)


def test_malformed_json_request(ctx):

    response = ctx["client"].post(
        BASE,
        headers={
            **ctx["headers"],
            "Content-Type": "application/json",
        },
        content='{"name":',
    )

    result = check(response, 422)

    assert result["detail"] == (
        "Request validation failed."
    )


def test_validation_error_does_not_expose_input(ctx):

    sensitive_marker = (
        "SYNTHETIC_PRIVATE_TEST_VALUE"
    )

    response = ctx["client"].post(
        BASE,
        headers=ctx["headers"],
        json={
            **ctx["payload"],
            "capacity": sensitive_marker,
        },
    )

    check(response, 422)

    assert sensitive_marker not in response.text


def test_same_day_trip_is_allowed(ctx):

    response = ctx["client"].post(
        BASE,
        headers=ctx["headers"],
        json={
            **ctx["payload"],
            "start_date": "2027-03-10",
            "end_date": "2027-03-10",
        },
    )

    result = check(response, 201)

    assert result["start_date"] == result["end_date"]


def test_financial_closure_guard(ctx):

    for status in [
        "planning",
        "confirmed",
        "in_progress",
        "completed",
    ]:

        response = ctx["client"].patch(
            f"{ctx['url']}/status",
            headers=ctx["headers"],
            json={"status": status},
        )

        check(response, 200)

    response = ctx["client"].patch(
        f"{ctx['url']}/status",
        headers=ctx["headers"],
        json={"status": "closed"},
    )

    check(response, 409)

    response = ctx["client"].get(
        ctx["url"],
        headers=ctx["headers"],
    )

    result = check(response, 200)

    assert result["status"] == "completed"


def test_cancelled_trip_cannot_return_to_planning(ctx):

    response = ctx["client"].post(
        f"{ctx['url']}/cancel",
        headers=ctx["headers"],
    )

    check(response, 200)

    response = ctx["client"].patch(
        f"{ctx['url']}/status",
        headers=ctx["headers"],
        json={"status": "planning"},
    )

    check(response, 409)
