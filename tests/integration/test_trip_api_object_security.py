from uuid import uuid4, UUID

import pytest

from app.database.models import (
    Group,
    GroupMembership,
    Trip,
    TripParticipant,
    TripInvitation,
)

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


BASE = "/api/trips"


def check_status(response, expected):

    assert response.status_code == expected, (
        f"Expected {expected}, "
        f"received {response.status_code}"
    )


def add_player(client, headers, trip_id, user_id):

    response = client.post(
        f"{BASE}/{trip_id}/participants",
        headers=headers,
        json={
            "user_id": str(user_id),
            "role": "player",
        },
    )

    check_status(response, 201)

    return response.json()


def create_invitation(client, headers, trip_id, user_id):

    response = client.post(
        f"{BASE}/{trip_id}/invitations",
        headers=headers,
        json={
            "invited_user_id": str(user_id),
            "role": "player",
            "expires_in_hours": 72,
        },
    )

    check_status(response, 201)

    return response.json()


@pytest.fixture
def cross_trip_context(
    integration_db,
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
    api_trip,
):

    organizer_a = auth_headers(
        test_users.organizer.id
    )

    organizer_b = auth_headers(
        test_users.co_organizer.id
    )

    group_b = Group(
        name=f"Independent Golf Group {uuid4().hex}",
        description="Cross-trip security test group",
        created_by=test_users.co_organizer.id,
        is_active=True,
    )

    integration_db.add(group_b)
    integration_db.flush()

    integration_db.add(
        GroupMembership(
            group_id=group_b.id,
            user_id=test_users.co_organizer.id,
            role="organizer",
            is_active=True,
        )
    )

    integration_db.commit()

    payload_b = {
        **trip_api_payload,
        "group_id": str(group_b.id),
        "name": "Independent Private Golf Trip",
    }

    response = trip_api_client.post(
        BASE,
        headers=organizer_b,
        json=payload_b,
    )

    check_status(response, 201)

    trip_b = response.json()

    participant_a = add_player(
        trip_api_client,
        organizer_a,
        api_trip["id"],
        test_users.player_a.id,
    )

    participant_b = add_player(
        trip_api_client,
        organizer_b,
        trip_b["id"],
        test_users.player_b.id,
    )

    invitation_a = create_invitation(
        trip_api_client,
        organizer_a,
        api_trip["id"],
        test_users.guest.id,
    )

    invitation_b = create_invitation(
        trip_api_client,
        organizer_b,
        trip_b["id"],
        test_users.spectator.id,
    )

    return {
        "trip_a": api_trip,
        "trip_b": trip_b,
        "organizer_a": organizer_a,
        "organizer_b": organizer_b,
        "participant_a": participant_a,
        "participant_b": participant_b,
        "invitation_a": invitation_a,
        "invitation_b": invitation_b,
    }


def test_organizers_only_list_own_trips(
    trip_api_client,
    cross_trip_context,
):

    ctx = cross_trip_context

    for suffix in ["a", "b"]:

        response = trip_api_client.get(
            BASE,
            headers=ctx[f"organizer_{suffix}"],
        )

        check_status(response, 200)

        result = response.json()

        assert result["total"] == 1

        assert result["items"][0]["id"] == (
            ctx[f"trip_{suffix}"]["id"]
        )


@pytest.mark.parametrize(
    "operation",
    [
        "view",
        "update",
        "status",
        "cancel",
        "list_participants",
        "add_participant",
        "get_participant",
        "change_role",
        "remove_participant",
        "reactivate_participant",
        "create_invitation",
        "list_invitations",
        "revoke_invitation",
        "rsvp",
        "update_rsvp",
        "rsvp_history",
        "rsvp_summary",
    ],
)
def test_foreign_trip_access_denied(
    trip_api_client,
    cross_trip_context,
    test_users,
    operation,
):

    ctx = cross_trip_context

    headers = ctx["organizer_a"]

    url = f"{BASE}/{ctx['trip_b']['id']}"

    participant_id = ctx["participant_b"]["id"]
    invitation_id = ctx["invitation_b"]["id"]

    participant_url = (
        f"{url}/participants/{participant_id}"
    )

    operations = {
        "view": ("GET", url, None),

        "update": (
            "PATCH", url,
            {"name": "Unauthorized Trip Update"},
        ),

        "status": (
            "PATCH", f"{url}/status",
            {"status": "planning"},
        ),

        "cancel": (
            "POST", f"{url}/cancel", None,
        ),

        "list_participants": (
            "GET", f"{url}/participants", None,
        ),

        "add_participant": (
            "POST", f"{url}/participants",
            {
                "user_id": str(test_users.outsider.id),
                "role": "player",
            },
        ),

        "get_participant": (
            "GET", participant_url, None,
        ),

        "change_role": (
            "PATCH", f"{participant_url}/role",
            {"role": "organizer"},
        ),

        "remove_participant": (
            "DELETE", participant_url, None,
        ),

        "reactivate_participant": (
            "POST",
            f"{participant_url}/reactivate",
            None,
        ),

        "create_invitation": (
            "POST", f"{url}/invitations",
            {
                "invited_user_id": str(
                    test_users.outsider.id
                ),
                "role": "player",
            },
        ),

        "list_invitations": (
            "GET", f"{url}/invitations", None,
        ),

        "revoke_invitation": (
            "DELETE",
            f"{url}/invitations/{invitation_id}",
            None,
        ),

        "rsvp": (
            "GET", f"{url}/rsvp", None,
        ),

        "update_rsvp": (
            "PATCH", f"{url}/rsvp",
            {"status": "confirmed"},
        ),

        "rsvp_history": (
            "GET", f"{url}/rsvp/history", None,
        ),

        "rsvp_summary": (
            "GET", f"{url}/rsvp/summary", None,
        ),
    }

    method, path, body = operations[operation]

    kwargs = {"headers": headers}

    if body is not None:
        kwargs["json"] = body

    response = trip_api_client.request(
        method,
        path,
        **kwargs,
    )

    check_status(response, 403)


@pytest.mark.parametrize(
    "operation",
    ["view", "change_role", "remove", "reactivate"],
)
def test_foreign_participant_id_in_own_trip(
    trip_api_client,
    cross_trip_context,
    operation,
):

    ctx = cross_trip_context

    own_trip_id = ctx["trip_a"]["id"]

    foreign_participant_id = (
        ctx["participant_b"]["id"]
    )

    url = (
        f"{BASE}/{own_trip_id}/participants/"
        f"{foreign_participant_id}"
    )

    headers = ctx["organizer_a"]

    if operation == "view":

        response = trip_api_client.get(
            url,
            headers=headers,
        )

    elif operation == "change_role":

        response = trip_api_client.patch(
            f"{url}/role",
            headers=headers,
            json={"role": "organizer"},
        )

    elif operation == "remove":

        response = trip_api_client.delete(
            url,
            headers=headers,
        )

    else:

        response = trip_api_client.post(
            f"{url}/reactivate",
            headers=headers,
        )

    check_status(response, 403)


def test_foreign_invitation_id_in_own_trip(
    trip_api_client,
    cross_trip_context,
):

    ctx = cross_trip_context

    response = trip_api_client.delete(
        f"{BASE}/{ctx['trip_a']['id']}/invitations/"
        f"{ctx['invitation_b']['id']}",
        headers=ctx["organizer_a"],
    )

    check_status(response, 403)


@pytest.mark.parametrize(
    "operation",
    ["view", "redeem"],
)
def test_foreign_invitation_token_rejected(
    trip_api_client,
    cross_trip_context,
    auth_headers,
    test_users,
    operation,
):

    ctx = cross_trip_context

    response = trip_api_client.post(
        f"{BASE}/invitations/{operation}",
        headers=auth_headers(test_users.guest.id),
        json={
            "token": ctx["invitation_b"][
                "invitation_token"
            ],
        },
    )

    check_status(response, 403)


@pytest.mark.parametrize(
    "operation",
    ["view", "rsvp", "rsvp_history", "update_rsvp"],
)
def test_player_cannot_access_foreign_trip(
    trip_api_client,
    cross_trip_context,
    auth_headers,
    test_users,
    operation,
):

    ctx = cross_trip_context

    url = f"{BASE}/{ctx['trip_b']['id']}"

    headers = auth_headers(
        test_users.player_a.id
    )

    if operation == "view":

        response = trip_api_client.get(
            url,
            headers=headers,
        )

    elif operation == "rsvp":

        response = trip_api_client.get(
            f"{url}/rsvp",
            headers=headers,
        )

    elif operation == "rsvp_history":

        response = trip_api_client.get(
            f"{url}/rsvp/history",
            headers=headers,
        )

    else:

        response = trip_api_client.patch(
            f"{url}/rsvp",
            headers=headers,
            json={"status": "confirmed"},
        )

    check_status(response, 403)


def test_nonexistent_trip_matches_denied_trip(
    trip_api_client,
    cross_trip_context,
):

    ctx = cross_trip_context

    foreign = trip_api_client.get(
        f"{BASE}/{ctx['trip_b']['id']}",
        headers=ctx["organizer_a"],
    )

    missing = trip_api_client.get(
        f"{BASE}/{uuid4()}",
        headers=ctx["organizer_a"],
    )

    check_status(foreign, 403)
    check_status(missing, 403)

    assert foreign.json() == missing.json()


def test_foreign_group_trip_creation_denied(
    trip_api_client,
    cross_trip_context,
    trip_api_payload,
):

    ctx = cross_trip_context

    response = trip_api_client.post(
        BASE,
        headers=ctx["organizer_a"],
        json={
            **trip_api_payload,
            "group_id": ctx["trip_b"]["group_id"],
        },
    )

    check_status(response, 403)


def test_denied_requests_preserve_foreign_data(
    trip_api_client,
    cross_trip_context,
    integration_db,
):

    ctx = cross_trip_context

    trip_id = ctx["trip_b"]["id"]
    participant_id = ctx["participant_b"]["id"]
    invitation_id = ctx["invitation_b"]["id"]

    headers = ctx["organizer_a"]

    response = trip_api_client.patch(
        f"{BASE}/{trip_id}",
        headers=headers,
        json={"name": "Unauthorized Name"},
    )

    check_status(response, 403)

    response = trip_api_client.delete(
        f"{BASE}/{trip_id}/participants/{participant_id}",
        headers=headers,
    )

    check_status(response, 403)

    response = trip_api_client.delete(
        f"{BASE}/{trip_id}/invitations/{invitation_id}",
        headers=headers,
    )

    check_status(response, 403)

    integration_db.expire_all()

    trip = integration_db.get(
        Trip,
        UUID(trip_id),
    )

    participant = integration_db.get(
        TripParticipant,
        UUID(participant_id),
    )

    invitation = integration_db.get(
        TripInvitation,
        UUID(invitation_id),
    )

    assert trip.name == ctx["trip_b"]["name"]
    assert trip.status == "draft"
    assert participant.is_active is True
    assert participant.role == "player"
    assert invitation.revoked_at is None


def test_valid_recipient_can_redeem_foreign_trip_invitation(
    trip_api_client,
    cross_trip_context,
    auth_headers,
    test_users,
):

    ctx = cross_trip_context

    response = trip_api_client.post(
        f"{BASE}/invitations/redeem",
        headers=auth_headers(
            test_users.spectator.id
        ),
        json={
            "token": ctx["invitation_b"][
                "invitation_token"
            ],
        },
    )

    check_status(response, 200)

    result = response.json()

    assert result["trip_id"] == ctx["trip_b"]["id"]

    assert result["user_id"] == str(
        test_users.spectator.id
    )

    assert result["rsvp_status"] == "viewed"
