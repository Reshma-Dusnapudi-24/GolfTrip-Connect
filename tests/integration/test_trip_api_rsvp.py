from uuid import UUID

import pytest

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


RSVP_STATES = {
    "invited",
    "viewed",
    "interested",
    "confirmed",
    "declined",
    "waitlisted",
}


def check(response, expected=200):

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
    api_trip,
):

    return {
        "client": trip_api_client,
        "url": f"/api/trips/{api_trip['id']}",
        "trip_id": api_trip["id"],
        "organizer": auth_headers(
            test_users.organizer.id
        ),
        "headers": auth_headers,
        "users": test_users,
    }


def add_player(ctx, name, role="player"):

    user = getattr(ctx["users"], name)

    return check(
        ctx["client"].post(
            f"{ctx['url']}/participants",
            headers=ctx["organizer"],
            json={
                "user_id": str(user.id),
                "role": role,
            },
        ),
        201,
    )


def player_headers(ctx, name):

    user = getattr(ctx["users"], name)

    return ctx["headers"](user.id)


def respond(
    ctx,
    name,
    status,
    expected=200,
    reason=None,
):

    payload = {"status": status}

    if reason is not None:
        payload["reason"] = reason

    return check(
        ctx["client"].patch(
            f"{ctx['url']}/rsvp",
            headers=player_headers(ctx, name),
            json=payload,
        ),
        expected,
    )


def own_rsvp(ctx, name, expected=200):

    return check(
        ctx["client"].get(
            f"{ctx['url']}/rsvp",
            headers=player_headers(ctx, name),
        ),
        expected,
    )


def history(ctx, name):

    return check(
        ctx["client"].get(
            f"{ctx['url']}/rsvp/history",
            headers=player_headers(ctx, name),
        )
    )


def summary(ctx):

    return check(
        ctx["client"].get(
            f"{ctx['url']}/rsvp/summary",
            headers=ctx["organizer"],
        )
    )


def set_capacity(ctx, capacity, expected=200):

    return check(
        ctx["client"].patch(
            ctx["url"],
            headers=ctx["organizer"],
            json={"capacity": capacity},
        ),
        expected,
    )


def set_status(ctx, status, expected=200):

    return check(
        ctx["client"].patch(
            f"{ctx['url']}/status",
            headers=ctx["organizer"],
            json={"status": status},
        ),
        expected,
    )


def remove_player(ctx, participant_id):

    return check(
        ctx["client"].delete(
            f"{ctx['url']}/participants/"
            f"{participant_id}",
            headers=ctx["organizer"],
        )
    )


@pytest.fixture
def full_trip(ctx):

    add_player(ctx, "player_a")
    add_player(ctx, "player_b")

    first = respond(
        ctx, "player_a", "confirmed"
    )

    second = respond(
        ctx, "player_b", "confirmed"
    )

    assert first["rsvp_status"] == "confirmed"
    assert second["rsvp_status"] == "waitlisted"

    return ctx


def test_initial_capacity_summary(ctx):

    result = summary(ctx)

    assert result["capacity"] == 2
    assert result["confirmed_capacity_count"] == 1
    assert result["available_capacity"] == 1
    assert result["is_full"] is False
    assert result["total_active_participants"] == 1

    assert set(result["rsvp_counts"]) == RSVP_STATES

    assert result["rsvp_counts"]["confirmed"] == 1


def test_new_player_is_invited(ctx):

    participant = add_player(ctx, "player_a")

    assert participant["rsvp_status"] == "invited"

    result = own_rsvp(ctx, "player_a")

    assert result["rsvp_status"] == "invited"


@pytest.mark.parametrize(
    "status",
    ["interested", "confirmed", "declined"],
)
def test_valid_rsvp_responses(ctx, status):

    add_player(ctx, "player_a")

    result = respond(
        ctx, "player_a", status
    )

    assert result["rsvp_status"] == status

    assert own_rsvp(
        ctx, "player_a"
    )["rsvp_status"] == status


def test_interested_does_not_consume_capacity(ctx):

    add_player(ctx, "player_a")

    respond(ctx, "player_a", "interested")

    result = summary(ctx)

    assert result["confirmed_capacity_count"] == 1
    assert result["available_capacity"] == 1
    assert result["rsvp_counts"]["interested"] == 1


def test_confirmed_player_consumes_capacity(ctx):

    add_player(ctx, "player_a")

    respond(ctx, "player_a", "confirmed")

    result = summary(ctx)

    assert result["confirmed_capacity_count"] == 2
    assert result["available_capacity"] == 0
    assert result["is_full"] is True


def test_full_trip_waitlists_next_player(full_trip):

    ctx = full_trip

    result = own_rsvp(ctx, "player_b")

    assert result["rsvp_status"] == "waitlisted"

    counts = summary(ctx)

    assert counts["confirmed_capacity_count"] == 2
    assert counts["rsvp_counts"]["waitlisted"] == 1


def test_capacity_one_is_already_full(ctx):

    set_capacity(ctx, 1)

    add_player(ctx, "player_a")

    result = respond(
        ctx, "player_a", "confirmed"
    )

    assert result["rsvp_status"] == "waitlisted"

    assert summary(ctx)["available_capacity"] == 0


def test_unlimited_capacity(ctx):

    set_capacity(ctx, None)

    add_player(ctx, "player_a")
    add_player(ctx, "player_b")
    add_player(ctx, "guest")

    for name in [
        "player_a",
        "player_b",
        "guest",
    ]:

        result = respond(
            ctx, name, "confirmed"
        )

        assert result["rsvp_status"] == "confirmed"

    result = summary(ctx)

    assert result["capacity"] is None
    assert result["available_capacity"] is None
    assert result["is_full"] is False
    assert result["confirmed_capacity_count"] == 4


def test_repeated_confirmation_is_idempotent(ctx):

    add_player(ctx, "player_a")

    respond(ctx, "player_a", "confirmed")

    before = history(ctx, "player_a")

    result = respond(
        ctx, "player_a", "confirmed"
    )

    after = history(ctx, "player_a")

    assert result["rsvp_status"] == "confirmed"
    assert before == after

    assert summary(
        ctx
    )["confirmed_capacity_count"] == 2


def test_repeated_waitlisting_is_idempotent(full_trip):

    ctx = full_trip

    before = history(ctx, "player_b")

    result = respond(
        ctx, "player_b", "confirmed"
    )

    assert result["rsvp_status"] == "waitlisted"

    assert history(ctx, "player_b") == before


def test_decline_releases_capacity(full_trip):

    ctx = full_trip

    respond(ctx, "player_a", "declined")

    result = summary(ctx)

    assert result["confirmed_capacity_count"] == 1
    assert result["available_capacity"] == 1
    assert result["is_full"] is False


def test_waitlisted_player_can_retry(full_trip):

    ctx = full_trip

    respond(ctx, "player_a", "declined")

    result = respond(
        ctx, "player_b", "confirmed"
    )

    assert result["rsvp_status"] == "confirmed"

    result = summary(ctx)

    assert result["confirmed_capacity_count"] == 2
    assert result["rsvp_counts"]["waitlisted"] == 0


def test_capacity_increase_allows_confirmation(full_trip):

    ctx = full_trip

    set_capacity(ctx, 3)

    assert summary(ctx)["available_capacity"] == 1

    result = respond(
        ctx, "player_b", "confirmed"
    )

    assert result["rsvp_status"] == "confirmed"

    assert summary(ctx)["is_full"] is True


def test_capacity_reduction_below_confirmed_rejected(
    full_trip,
    integration_db,
):

    ctx = full_trip

    set_capacity(ctx, 1, expected=409)

    integration_db.expire_all()

    trip = integration_db.get(
        Trip,
        UUID(ctx["trip_id"]),
    )

    assert trip.capacity == 2

    assert summary(ctx)["confirmed_capacity_count"] == 2


def test_capacity_equal_to_confirmed_allowed(ctx):

    set_capacity(ctx, 1)

    result = summary(ctx)

    assert result["capacity"] == 1
    assert result["is_full"] is True


def test_removed_player_releases_capacity(ctx):

    participant = add_player(ctx, "player_a")

    respond(ctx, "player_a", "confirmed")

    removed = remove_player(
        ctx, participant["id"]
    )

    assert removed["is_active"] is False

    result = summary(ctx)

    assert result["confirmed_capacity_count"] == 1
    assert result["total_active_participants"] == 1
    assert result["available_capacity"] == 1


def test_removed_player_cannot_update_rsvp(ctx):

    participant = add_player(ctx, "player_a")

    remove_player(ctx, participant["id"])

    respond(
        ctx,
        "player_a",
        "confirmed",
        expected=403,
    )


def test_reactivation_resets_rsvp(ctx):

    participant = add_player(ctx, "player_a")

    respond(ctx, "player_a", "confirmed")

    remove_player(ctx, participant["id"])

    result = check(
        ctx["client"].post(
            f"{ctx['url']}/participants/"
            f"{participant['id']}/reactivate",
            headers=ctx["organizer"],
        )
    )

    assert result["is_active"] is True
    assert result["rsvp_status"] == "invited"

    assert summary(ctx)["available_capacity"] == 1


def test_outsider_cannot_update_rsvp(ctx):

    respond(
        ctx,
        "outsider",
        "confirmed",
        expected=403,
    )

    assert summary(ctx)["total_active_participants"] == 1


@pytest.mark.parametrize(
    "status",
    [
        "invited",
        "viewed",
        "waitlisted",
        "invalid",
        "",
        None,
    ],
)
def test_invalid_rsvp_status_rejected(ctx, status):

    add_player(ctx, "player_a")

    respond(
        ctx,
        "player_a",
        status,
        expected=422,
    )

    assert own_rsvp(
        ctx, "player_a"
    )["rsvp_status"] == "invited"


def test_rsvp_blocked_after_trip_confirmation(ctx):

    add_player(ctx, "player_a")

    set_status(ctx, "planning")

    set_status(ctx, "confirmed")

    respond(
        ctx,
        "player_a",
        "confirmed",
        expected=409,
    )

    assert own_rsvp(
        ctx, "player_a"
    )["rsvp_status"] == "invited"


def test_rsvp_blocked_after_trip_cancellation(ctx):

    add_player(ctx, "player_a")

    check(
        ctx["client"].post(
            f"{ctx['url']}/cancel",
            headers=ctx["organizer"],
        )
    )

    respond(
        ctx,
        "player_a",
        "confirmed",
        expected=409,
    )


def test_rsvp_history_preserves_transitions(ctx):

    add_player(ctx, "player_a")

    respond(ctx, "player_a", "interested")
    respond(ctx, "player_a", "confirmed")
    respond(ctx, "player_a", "declined")

    result = history(ctx, "player_a")

    transitions = {
        (
            item["previous_status"],
            item["new_status"],
        )
        for item in result
    }

    assert len(result) == 4

    assert transitions == {
        (None, "invited"),
        ("invited", "interested"),
        ("interested", "confirmed"),
        ("confirmed", "declined"),
    }


def test_rsvp_history_preserves_actor_and_reason(ctx):

    add_player(ctx, "player_a")

    respond(
        ctx,
        "player_a",
        "declined",
        reason="Schedule conflict",
    )

    result = history(ctx, "player_a")

    event = next(
        item for item in result
        if item["new_status"] == "declined"
    )

    assert event["changed_by"] == str(
        ctx["users"].player_a.id
    )

    assert event["reason"] == "Schedule conflict"
    assert event["created_at"]


def test_waitlist_history_records_capacity_reason(
    full_trip,
):

    result = history(full_trip, "player_b")

    event = next(
        item for item in result
        if item["new_status"] == "waitlisted"
    )

    assert event["previous_status"] == "invited"
    assert "capacity" in event["reason"].lower()


def test_rsvp_history_is_participant_specific(ctx):

    first = add_player(ctx, "player_a")
    second = add_player(ctx, "player_b")

    respond(ctx, "player_a", "interested")
    respond(ctx, "player_b", "declined")

    first_history = history(ctx, "player_a")
    second_history = history(ctx, "player_b")

    assert all(
        item["participant_id"] == first["id"]
        for item in first_history
    )

    assert all(
        item["participant_id"] == second["id"]
        for item in second_history
    )


def test_summary_matches_active_roster(full_trip):

    ctx = full_trip

    add_player(ctx, "guest")

    respond(ctx, "guest", "interested")

    result = summary(ctx)

    assert result["total_active_participants"] == 4

    assert result["rsvp_counts"] == {
        "invited": 0,
        "viewed": 0,
        "interested": 1,
        "confirmed": 2,
        "declined": 0,
        "waitlisted": 1,
    }

    assert sum(
        result["rsvp_counts"].values()
    ) == result["total_active_participants"]


def test_spectator_does_not_consume_capacity(
    ctx,
    integration_db,
):

    spectator = add_player(
        ctx,
        "spectator",
        role="spectator",
    )

    # Seed a confirmed spectator directly to verify
    # capacity accounting independently of RSVP permissions.

    stored = integration_db.get(
        TripParticipant,
        UUID(spectator["id"]),
    )

    stored.rsvp_status = "confirmed"

    integration_db.commit()

    result = summary(ctx)

    assert result["rsvp_counts"]["confirmed"] == 2
    assert result["confirmed_capacity_count"] == 1
    assert result["available_capacity"] == 1


def test_invitation_redemption_sets_viewed(ctx):

    created = check(
        ctx["client"].post(
            f"{ctx['url']}/invitations",
            headers=ctx["organizer"],
            json={
                "invited_user_id": str(
                    ctx["users"].guest.id
                ),
                "role": "player",
            },
        ),
        201,
    )

    result = check(
        ctx["client"].post(
            "/api/trips/invitations/redeem",
            headers=player_headers(ctx, "guest"),
            json={
                "token": created["invitation_token"]
            },
        )
    )

    assert result["rsvp_status"] == "viewed"

    counts = summary(ctx)

    assert counts["rsvp_counts"]["viewed"] == 1
    assert counts["confirmed_capacity_count"] == 1


def test_rsvp_is_persisted_in_database(
    ctx,
    integration_db,
):

    participant = add_player(ctx, "player_a")

    respond(ctx, "player_a", "confirmed")

    integration_db.expire_all()

    stored = integration_db.get(
        TripParticipant,
        UUID(participant["id"]),
    )

    assert stored.rsvp_status == "confirmed"

    events = integration_db.scalars(
        select(TripRSVPHistory).where(
            TripRSVPHistory.participant_id
            == stored.id
        )
    ).all()

    assert len(events) == 2

    assert any(
        event.previous_status == "invited"
        and event.new_status == "confirmed"
        for event in events
    )
