from uuid import UUID

from sqlalchemy import select

from app.database.models import (
    Trip,
    TripParticipant,
    TripRSVPHistory,
)

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


BASE = "/api/trips"


def assert_response(response, expected):

    assert response.status_code == expected, (
        f"Expected {expected}, "
        f"received {response.status_code}"
    )

    return response.json()


def trip_url(trip):

    return f"{BASE}/{trip['id']}"


def add_participant(
    client,
    headers,
    trip,
    user_id,
    role="player",
):

    response = client.post(
        f"{trip_url(trip)}/participants",
        headers=headers,
        json={
            "user_id": str(user_id),
            "role": role,
        },
    )

    return assert_response(response, 201)


def create_invitation(
    client,
    headers,
    trip,
    user_id,
):

    response = client.post(
        f"{trip_url(trip)}/invitations",
        headers=headers,
        json={
            "invited_user_id": str(user_id),
            "role": "player",
            "expires_in_hours": 72,
        },
    )

    return assert_response(response, 201)


def test_create_trip(
    trip_api_client,
    auth_headers,
    test_users,
    trip_api_payload,
):

    response = trip_api_client.post(
        BASE,
        headers=auth_headers(test_users.organizer.id),
        json=trip_api_payload,
    )

    result = assert_response(response, 201)

    assert result["name"] == trip_api_payload["name"]
    assert result["status"] == "draft"
    assert result["currency"] == "USD"
    assert result["capacity"] == 2
    assert result["is_active"] is True


def test_list_trips(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        BASE,
        headers=auth_headers(test_users.organizer.id),
    )

    result = assert_response(response, 200)

    assert result["total"] == 1
    assert result["items"][0]["id"] == api_trip["id"]


def test_get_trip_details(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        trip_url(api_trip),
        headers=auth_headers(test_users.organizer.id),
    )

    result = assert_response(response, 200)

    assert result["id"] == api_trip["id"]
    assert result["destination"] == "Hyderabad"


def test_update_trip(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.patch(
        trip_url(api_trip),
        headers=auth_headers(test_users.organizer.id),
        json={
            "name": "Updated Premium Golf Trip",
            "destination": "Bangalore",
            "capacity": 8,
        },
    )

    result = assert_response(response, 200)

    assert result["name"] == "Updated Premium Golf Trip"
    assert result["destination"] == "Bangalore"
    assert result["capacity"] == 8


def test_update_trip_status(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.patch(
        f"{trip_url(api_trip)}/status",
        headers=auth_headers(test_users.organizer.id),
        json={"status": "planning"},
    )

    result = assert_response(response, 200)

    assert result["status"] == "planning"


def test_cancel_trip(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.post(
        f"{trip_url(api_trip)}/cancel",
        headers=auth_headers(test_users.organizer.id),
    )

    result = assert_response(response, 200)

    assert result["status"] == "cancelled"


def test_add_trip_participant(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    result = add_participant(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.player_a.id,
    )

    assert result["user_id"] == str(test_users.player_a.id)
    assert result["role"] == "player"
    assert result["rsvp_status"] == "invited"
    assert result["is_active"] is True


def test_list_trip_participants(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    add_participant(
        trip_api_client,
        headers,
        api_trip,
        test_users.player_a.id,
    )

    response = trip_api_client.get(
        f"{trip_url(api_trip)}/participants",
        headers=headers,
    )

    result = assert_response(response, 200)

    assert len(result) == 2

    roles = {item["role"] for item in result}

    assert roles == {"organizer", "player"}


def test_get_participant_details(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    participant = add_participant(
        trip_api_client,
        headers,
        api_trip,
        test_users.player_a.id,
    )

    response = trip_api_client.get(
        f"{trip_url(api_trip)}/participants/{participant['id']}",
        headers=headers,
    )

    result = assert_response(response, 200)

    assert result["id"] == participant["id"]


def test_update_participant_role(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    participant = add_participant(
        trip_api_client,
        headers,
        api_trip,
        test_users.player_a.id,
    )

    response = trip_api_client.patch(
        f"{trip_url(api_trip)}/participants/{participant['id']}/role",
        headers=headers,
        json={"role": "captain"},
    )

    result = assert_response(response, 200)

    assert result["role"] == "captain"


def test_remove_participant(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    participant = add_participant(
        trip_api_client,
        headers,
        api_trip,
        test_users.player_a.id,
    )

    response = trip_api_client.delete(
        f"{trip_url(api_trip)}/participants/{participant['id']}",
        headers=headers,
    )

    result = assert_response(response, 200)

    assert result["is_active"] is False


def test_reactivate_participant(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    participant = add_participant(
        trip_api_client,
        headers,
        api_trip,
        test_users.player_a.id,
    )

    url = (
        f"{trip_url(api_trip)}/participants/"
        f"{participant['id']}"
    )

    response = trip_api_client.delete(
        url,
        headers=headers,
    )

    assert_response(response, 200)

    response = trip_api_client.post(
        f"{url}/reactivate",
        headers=headers,
    )

    result = assert_response(response, 200)

    assert result["is_active"] is True
    assert result["rsvp_status"] == "invited"


def test_create_invitation(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    invitation = create_invitation(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.guest.id,
    )

    assert invitation["trip_id"] == api_trip["id"]
    assert invitation["role"] == "player"
    assert invitation["invitation_token"]
    assert invitation["expires_at"]
    assert invitation["redeemed_at"] is None
    assert "token_hash" not in invitation


def test_list_invitations(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    invitation = create_invitation(
        trip_api_client,
        headers,
        api_trip,
        test_users.guest.id,
    )

    response = trip_api_client.get(
        f"{trip_url(api_trip)}/invitations",
        headers=headers,
    )

    result = assert_response(response, 200)

    assert len(result) == 1
    assert result[0]["id"] == invitation["id"]
    assert "invitation_token" not in result[0]
    assert "token_hash" not in result[0]


def test_view_invitation(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    invitation = create_invitation(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.guest.id,
    )

    response = trip_api_client.post(
        f"{BASE}/invitations/view",
        headers=auth_headers(test_users.guest.id),
        json={
            "token": invitation["invitation_token"],
        },
    )

    result = assert_response(response, 200)

    assert result["viewed_at"] is not None
    assert result["redeemed_at"] is None


def test_redeem_invitation(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    invitation = create_invitation(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.guest.id,
    )

    response = trip_api_client.post(
        f"{BASE}/invitations/redeem",
        headers=auth_headers(test_users.guest.id),
        json={
            "token": invitation["invitation_token"],
        },
    )

    result = assert_response(response, 200)

    assert result["trip_id"] == api_trip["id"]
    assert result["user_id"] == str(test_users.guest.id)
    assert result["rsvp_status"] == "viewed"


def test_revoke_invitation(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    headers = auth_headers(test_users.organizer.id)

    invitation = create_invitation(
        trip_api_client,
        headers,
        api_trip,
        test_users.guest.id,
    )

    response = trip_api_client.delete(
        f"{trip_url(api_trip)}/invitations/{invitation['id']}",
        headers=headers,
    )

    result = assert_response(response, 200)

    assert result["revoked_at"] is not None


def test_get_own_rsvp(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    add_participant(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.player_a.id,
    )

    response = trip_api_client.get(
        f"{trip_url(api_trip)}/rsvp",
        headers=auth_headers(test_users.player_a.id),
    )

    result = assert_response(response, 200)

    assert result["rsvp_status"] == "invited"
    assert result["user_id"] == str(test_users.player_a.id)


def test_update_own_rsvp(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    add_participant(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.player_a.id,
    )

    response = trip_api_client.patch(
        f"{trip_url(api_trip)}/rsvp",
        headers=auth_headers(test_users.player_a.id),
        json={"status": "confirmed"},
    )

    result = assert_response(response, 200)

    assert result["rsvp_status"] == "confirmed"


def test_get_own_rsvp_history(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    add_participant(
        trip_api_client,
        auth_headers(test_users.organizer.id),
        api_trip,
        test_users.player_a.id,
    )

    headers = auth_headers(test_users.player_a.id)

    response = trip_api_client.patch(
        f"{trip_url(api_trip)}/rsvp",
        headers=headers,
        json={"status": "interested"},
    )

    assert_response(response, 200)

    response = trip_api_client.get(
        f"{trip_url(api_trip)}/rsvp/history",
        headers=headers,
    )

    result = assert_response(response, 200)

    transitions = {
        (item["previous_status"], item["new_status"])
        for item in result
    }

    assert (None, "invited") in transitions
    assert ("invited", "interested") in transitions


def test_get_rsvp_summary(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    response = trip_api_client.get(
        f"{trip_url(api_trip)}/rsvp/summary",
        headers=auth_headers(test_users.organizer.id),
    )

    result = assert_response(response, 200)

    assert result["capacity"] == 2
    assert result["confirmed_capacity_count"] == 1
    assert result["available_capacity"] == 1
    assert result["is_full"] is False
    assert result["rsvp_counts"]["confirmed"] == 1


def test_complete_trip_planning_workflow(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
    integration_db,
):

    organizer = auth_headers(test_users.organizer.id)
    player_a = auth_headers(test_users.player_a.id)
    player_b = auth_headers(test_users.player_b.id)

    url = trip_url(api_trip)

    response = trip_api_client.patch(
        f"{url}/status",
        headers=organizer,
        json={"status": "planning"},
    )

    assert_response(response, 200)

    add_participant(
        trip_api_client,
        organizer,
        api_trip,
        test_users.player_a.id,
    )

    add_participant(
        trip_api_client,
        organizer,
        api_trip,
        test_users.player_b.id,
    )

    response = trip_api_client.patch(
        f"{url}/rsvp",
        headers=player_a,
        json={"status": "confirmed"},
    )

    result = assert_response(response, 200)
    assert result["rsvp_status"] == "confirmed"

    response = trip_api_client.patch(
        f"{url}/rsvp",
        headers=player_b,
        json={"status": "confirmed"},
    )

    result = assert_response(response, 200)
    assert result["rsvp_status"] == "waitlisted"

    response = trip_api_client.get(
        f"{url}/rsvp/summary",
        headers=organizer,
    )

    summary = assert_response(response, 200)

    assert summary["confirmed_capacity_count"] == 2
    assert summary["available_capacity"] == 0
    assert summary["is_full"] is True
    assert summary["rsvp_counts"]["waitlisted"] == 1

    response = trip_api_client.patch(
        f"{url}/rsvp",
        headers=player_a,
        json={"status": "declined"},
    )

    assert_response(response, 200)

    response = trip_api_client.patch(
        f"{url}/rsvp",
        headers=player_b,
        json={"status": "confirmed"},
    )

    result = assert_response(response, 200)
    assert result["rsvp_status"] == "confirmed"

    response = trip_api_client.patch(
        f"{url}/status",
        headers=organizer,
        json={"status": "confirmed"},
    )

    result = assert_response(response, 200)
    assert result["status"] == "confirmed"

    integration_db.expire_all()

    stored_trip = integration_db.get(
        Trip,
        UUID(api_trip["id"]),
    )

    assert stored_trip.status == "confirmed"

    participant = integration_db.scalar(
        select(TripParticipant).where(
            TripParticipant.trip_id == stored_trip.id,
            TripParticipant.user_id == test_users.player_b.id,
        )
    )

    assert participant.rsvp_status == "confirmed"

    history = integration_db.scalars(
        select(TripRSVPHistory).where(
            TripRSVPHistory.participant_id == participant.id
        )
    ).all()

    transitions = {
        (item.previous_status, item.new_status)
        for item in history
    }

    assert ("invited", "waitlisted") in transitions
    assert ("waitlisted", "confirmed") in transitions
