import pytest

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


BASE = "/api/trips"


# The "rsvp" column reads the caller's own participation. Organizers,
# co-organizers, financial coordinators and captains are golfers too: they RSVP,
# and the client needs this record to show the Edit Trip button.
ROLE_MATRIX = [
    ("organizer",             True,  True,  True,  True,  True,  True),
    ("co_organizer",          True,  True,  True,  False, False, True),
    ("financial_coordinator", True,  False, False, False, False, True),
    ("captain",               True,  False, False, False, False, True),
    ("player",                True,  False, False, False, False, True),
    ("guest",                 True,  False, False, False, False, True),
    ("spectator",             False, False, False, False, False, False),
]


def check_status(response, expected):

    assert response.status_code == expected, (
        f"Expected {expected}, "
        f"received {response.status_code}"
    )


def add_member(client, headers, trip_id, user_id, role):

    response = client.post(
        f"{BASE}/{trip_id}/participants",
        headers=headers,
        json={
            "user_id": str(user_id),
            "role": role,
        },
    )

    check_status(response, 201)

    return response.json()


@pytest.fixture
def role_context(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    trip_id = api_trip["id"]

    organizer_headers = auth_headers(
        test_users.organizer.id
    )

    users = {
        "organizer": test_users.organizer,
        "co_organizer": test_users.co_organizer,
        "financial_coordinator": test_users.player_b,
        "captain": test_users.outsider,
        "player": test_users.player_a,
        "guest": test_users.guest,
        "spectator": test_users.spectator,
    }

    participants = {}

    for role, user in users.items():

        if role == "organizer":
            continue

        participants[role] = add_member(
            trip_api_client,
            organizer_headers,
            trip_id,
            user.id,
            role,
        )

    return {
        "trip_id": trip_id,
        "users": users,
        "participants": participants,
        "organizer_headers": organizer_headers,
    }


OPERATIONS = [
    ("view", 1),
    ("update", 2),
    ("roster", 3),
    ("roles", 4),
    ("cancel", 5),
    ("rsvp", 6),
]


ROLE_CASES = [
    (row[0], operation, row[index])
    for row in ROLE_MATRIX
    for operation, index in OPERATIONS
]


@pytest.mark.parametrize(
    "role,operation,allowed",
    ROLE_CASES,
)
def test_role_permission_matrix(
    trip_api_client,
    auth_headers,
    role_context,
    role,
    operation,
    allowed,
):

    trip_id = role_context["trip_id"]

    headers = auth_headers(
        role_context["users"][role].id
    )

    url = f"{BASE}/{trip_id}"

    target = role_context["participants"]["player"]

    if operation == "view":

        response = trip_api_client.get(
            url,
            headers=headers,
        )

    elif operation == "update":

        response = trip_api_client.patch(
            url,
            headers=headers,
            json={"name": "Authorized Trip Update"},
        )

    elif operation == "roster":

        response = trip_api_client.get(
            f"{url}/participants",
            headers=headers,
        )

    elif operation == "roles":

        response = trip_api_client.patch(
            f"{url}/participants/{target['id']}/role",
            headers=headers,
            json={"role": "captain"},
        )

    elif operation == "cancel":

        response = trip_api_client.post(
            f"{url}/cancel",
            headers=headers,
        )

    elif operation == "rsvp":

        response = trip_api_client.get(
            f"{url}/rsvp",
            headers=headers,
        )

    else:

        pytest.fail("Unknown test operation")

    expected = 200 if allowed else 403

    check_status(response, expected)


@pytest.mark.parametrize(
    "user_key,expected",
    [
        ("organizer", 201),
        ("co_organizer", 403),
        ("player_a", 403),
        ("player_b", 403),
        ("guest", 403),
        ("spectator", 403),
        ("outsider", 403),
        ("inactive", 401),
    ],
)
def test_group_trip_creation_permission(
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
    user_key,
    expected,
):

    user = getattr(test_users, user_key)

    response = trip_api_client.post(
        BASE,
        headers=auth_headers(user.id),
        json=trip_api_payload,
    )

    check_status(response, expected)


@pytest.mark.parametrize(
    "target_role",
    ["player", "guest", "spectator"],
)
def test_co_organizer_can_add_standard_roles(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
    target_role,
):

    organizer = auth_headers(
        test_users.organizer.id
    )

    add_member(
        trip_api_client,
        organizer,
        api_trip["id"],
        test_users.co_organizer.id,
        "co_organizer",
    )

    participant = add_member(
        trip_api_client,
        auth_headers(test_users.co_organizer.id),
        api_trip["id"],
        test_users.player_a.id,
        target_role,
    )

    assert participant["role"] == target_role


@pytest.mark.parametrize(
    "target_role",
    [
        "organizer",
        "co_organizer",
        "financial_coordinator",
        "captain",
    ],
)
def test_co_organizer_cannot_assign_privileged_roles(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
    target_role,
):

    organizer = auth_headers(
        test_users.organizer.id
    )

    add_member(
        trip_api_client,
        organizer,
        api_trip["id"],
        test_users.co_organizer.id,
        "co_organizer",
    )

    response = trip_api_client.post(
        f"{BASE}/{api_trip['id']}/participants",
        headers=auth_headers(
            test_users.co_organizer.id
        ),
        json={
            "user_id": str(test_users.player_a.id),
            "role": target_role,
        },
    )

    check_status(response, 403)


@pytest.mark.parametrize(
    "role",
    [
        "financial_coordinator",
        "captain",
        "player",
        "guest",
        "spectator",
    ],
)
def test_non_manager_cannot_remove_participant(
    trip_api_client,
    auth_headers,
    role_context,
    role,
):

    trip_id = role_context["trip_id"]

    target = role_context["participants"]["player"]

    response = trip_api_client.delete(
        f"{BASE}/{trip_id}/participants/{target['id']}",
        headers=auth_headers(
            role_context["users"][role].id
        ),
    )

    check_status(response, 403)

    response = trip_api_client.get(
        f"{BASE}/{trip_id}/participants/{target['id']}",
        headers=role_context["organizer_headers"],
    )

    check_status(response, 200)

    assert response.json()["is_active"] is True


@pytest.mark.parametrize(
    "role",
    [
        "financial_coordinator",
        "captain",
        "player",
        "guest",
        "spectator",
    ],
)
def test_non_manager_cannot_list_invitations(
    trip_api_client,
    auth_headers,
    role_context,
    role,
):

    trip_id = role_context["trip_id"]

    response = trip_api_client.get(
        f"{BASE}/{trip_id}/invitations",
        headers=auth_headers(
            role_context["users"][role].id
        ),
    )

    check_status(response, 403)


@pytest.mark.parametrize(
    "role",
    [
        "financial_coordinator",
        "captain",
        "player",
        "guest",
        "spectator",
    ],
)
def test_non_manager_cannot_view_rsvp_summary(
    trip_api_client,
    auth_headers,
    role_context,
    role,
):

    trip_id = role_context["trip_id"]

    response = trip_api_client.get(
        f"{BASE}/{trip_id}/rsvp/summary",
        headers=auth_headers(
            role_context["users"][role].id
        ),
    )

    check_status(response, 403)


def test_player_cannot_promote_own_role(
    trip_api_client,
    auth_headers,
    role_context,
):

    trip_id = role_context["trip_id"]

    participant = role_context["participants"]["player"]

    url = (
        f"{BASE}/{trip_id}/participants/"
        f"{participant['id']}"
    )

    response = trip_api_client.patch(
        f"{url}/role",
        headers=auth_headers(
            role_context["users"]["player"].id
        ),
        json={"role": "organizer"},
    )

    check_status(response, 403)

    response = trip_api_client.get(
        url,
        headers=role_context["organizer_headers"],
    )

    check_status(response, 200)

    assert response.json()["role"] == "player"


def test_co_organizer_cannot_remove_organizer(
    trip_api_client,
    auth_headers,
    role_context,
):

    trip_id = role_context["trip_id"]

    response = trip_api_client.get(
        f"{BASE}/{trip_id}/participants",
        headers=role_context["organizer_headers"],
    )

    check_status(response, 200)

    organizer = next(
        item
        for item in response.json()
        if item["role"] == "organizer"
    )

    response = trip_api_client.delete(
        f"{BASE}/{trip_id}/participants/{organizer['id']}",
        headers=auth_headers(
            role_context["users"]["co_organizer"].id
        ),
    )

    check_status(response, 403)


def test_last_organizer_cannot_be_removed(
    trip_api_client,
    role_context,
):

    trip_id = role_context["trip_id"]

    headers = role_context["organizer_headers"]

    response = trip_api_client.get(
        f"{BASE}/{trip_id}/participants",
        headers=headers,
    )

    check_status(response, 200)

    organizer = next(
        item
        for item in response.json()
        if item["role"] == "organizer"
    )

    response = trip_api_client.delete(
        f"{BASE}/{trip_id}/participants/{organizer['id']}",
        headers=headers,
    )

    check_status(response, 409)


def test_removed_player_loses_trip_access(
    trip_api_client,
    auth_headers,
    role_context,
):

    trip_id = role_context["trip_id"]

    participant = role_context["participants"]["player"]

    response = trip_api_client.delete(
        f"{BASE}/{trip_id}/participants/{participant['id']}",
        headers=role_context["organizer_headers"],
    )

    check_status(response, 200)

    player_headers = auth_headers(
        role_context["users"]["player"].id
    )

    response = trip_api_client.get(
        f"{BASE}/{trip_id}",
        headers=player_headers,
    )

    check_status(response, 403)

    response = trip_api_client.get(
        f"{BASE}/{trip_id}/rsvp",
        headers=player_headers,
    )

    check_status(response, 403)

    response = trip_api_client.get(
        BASE,
        headers=player_headers,
    )

    check_status(response, 200)

    assert response.json()["total"] == 0


def test_denied_trip_update_does_not_change_data(
    trip_api_client,
    auth_headers,
    role_context,
):

    trip_id = role_context["trip_id"]

    url = f"{BASE}/{trip_id}"

    organizer = role_context["organizer_headers"]

    response = trip_api_client.get(
        url,
        headers=organizer,
    )

    check_status(response, 200)

    original_name = response.json()["name"]

    response = trip_api_client.patch(
        url,
        headers=auth_headers(
            role_context["users"]["player"].id
        ),
        json={"name": "Unauthorized Modification"},
    )

    check_status(response, 403)

    response = trip_api_client.get(
        url,
        headers=organizer,
    )

    check_status(response, 200)

    assert response.json()["name"] == original_name
