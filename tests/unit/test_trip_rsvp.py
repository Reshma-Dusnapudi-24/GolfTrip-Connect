from types import SimpleNamespace

import pytest

from fastapi import HTTPException

from app.modules.trips.enums import RSVPStatus

from app.modules.trips.rsvp_service import (
    require_rsvp_editable,
    validate_rsvp_request,
    resolve_rsvp_status,
)


@pytest.mark.parametrize(
    "current",
    [item.value for item in RSVPStatus],
)
@pytest.mark.parametrize(
    "requested",
    ["interested", "confirmed", "declined"],
)
def test_valid_rsvp_requests(current, requested):

    validate_rsvp_request(
        current,
        requested,
    )


@pytest.mark.parametrize(
    "requested",
    [
        "invited",
        "viewed",
        "waitlisted",
        "invalid",
    ],
)
def test_system_status_cannot_be_requested(requested):

    with pytest.raises(HTTPException) as exc:

        validate_rsvp_request(
            "invited",
            requested,
        )

    assert exc.value.status_code == 409


def test_invalid_current_status():

    with pytest.raises(HTTPException) as exc:

        validate_rsvp_request(
            "invalid",
            "confirmed",
        )

    assert exc.value.status_code == 409


@pytest.mark.parametrize(
    "current,requested,role,capacity,count,expected",
    [
        (
            "invited", "confirmed",
            "player", 8, 7, "confirmed",
        ),
        (
            "viewed", "confirmed",
            "player", 8, 8, "waitlisted",
        ),
        (
            "interested", "confirmed",
            "player", 8, 8, "waitlisted",
        ),
        (
            "waitlisted", "confirmed",
            "player", 8, 7, "confirmed",
        ),
        (
            "confirmed", "confirmed",
            "player", 8, 8, "confirmed",
        ),
        (
            "confirmed", "declined",
            "player", 8, 8, "declined",
        ),
        (
            "waitlisted", "declined",
            "player", 8, 8, "declined",
        ),
        (
            "invited", "interested",
            "player", 8, 8, "interested",
        ),
        (
            "declined", "confirmed",
            "player", 8, 7, "confirmed",
        ),
        (
            "declined", "confirmed",
            "player", 8, 8, "waitlisted",
        ),
        (
            "invited", "confirmed",
            "player", None, 100, "confirmed",
        ),
        (
            "invited", "confirmed",
            "guest", 8, 8, "waitlisted",
        ),
        (
            "invited", "confirmed",
            "guest", 8, 7, "confirmed",
        ),
        (
            "invited", "confirmed",
            "spectator", 8, 8, "confirmed",
        ),
        (
            "invited", "confirmed",
            "player", 1, 0, "confirmed",
        ),
        (
            "invited", "confirmed",
            "player", 1, 1, "waitlisted",
        ),
        (
            "confirmed", "interested",
            "player", 8, 8, "interested",
        ),
        (
            "waitlisted", "interested",
            "player", 8, 8, "interested",
        ),
    ],
)
def test_capacity_resolution(
    current,
    requested,
    role,
    capacity,
    count,
    expected,
):

    actual = resolve_rsvp_status(
        current_status=current,
        requested_status=requested,
        role=role,
        capacity=capacity,
        confirmed_count=count,
    )

    assert actual == expected


@pytest.mark.parametrize(
    "status",
    ["draft", "planning"],
)
def test_rsvp_editable_status(status):

    require_rsvp_editable(
        SimpleNamespace(status=status)
    )


@pytest.mark.parametrize(
    "status",
    [
        "confirmed",
        "in_progress",
        "completed",
        "closed",
        "cancelled",
    ],
)
def test_rsvp_locked_status(status):

    with pytest.raises(HTTPException) as exc:

        require_rsvp_editable(
            SimpleNamespace(status=status)
        )

    assert exc.value.status_code == 409
