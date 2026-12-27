from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.trips.schemas import (
    TripCreate,
    TripUpdate,
    TripStatusUpdate,
    TripParticipantCreate,
    TripParticipantRoleUpdate,
    TripInvitationCreate,
    TripInvitationResponse,
    TripInvitationCreatedResponse,
    TripInvitationRedeem,
    TripRSVPUpdate,
)


GROUP_ID = uuid4()
USER_ID = uuid4()


def create_trip(**overrides):
    data = {
        "group_id": GROUP_ID,
        "name": "Dubai Golf Weekend",
    }
    data.update(overrides)
    return TripCreate(**data)


# Positive validation tests

def test_create_valid_trip():
    trip = create_trip(
        destination="Dubai",
        start_date="2027-02-12",
        end_date="2027-02-15",
        capacity=12,
    )
    assert trip.name == "Dubai Golf Weekend"
    assert trip.capacity == 12


def test_create_draft_without_dates():
    trip = create_trip()
    assert trip.start_date is None
    assert trip.end_date is None


def test_default_currency():
    assert create_trip().currency == "USD"


def test_currency_normalization():
    assert create_trip(currency="usd").currency == "USD"


def test_trip_name_whitespace_normalization():
    assert create_trip(name="  Golf Trip  ").name == "Golf Trip"


# Negative validation tests

@pytest.mark.parametrize(
    "name",
    ["", "   ", "A" * 151],
)
def test_invalid_trip_name(name):
    with pytest.raises(ValidationError):
        create_trip(name=name)


def test_invalid_trip_dates():
    with pytest.raises(ValidationError):
        create_trip(
            start_date="2027-02-15",
            end_date="2027-02-12",
        )


@pytest.mark.parametrize(
    "capacity",
    [0, -1, 2.5, True, "12", 2147483648],
)
def test_invalid_capacity(capacity):
    with pytest.raises(ValidationError):
        create_trip(capacity=capacity)


@pytest.mark.parametrize(
    "currency",
    ["123", "US", "USDD", "U$D"],
)
def test_invalid_currency(currency):
    with pytest.raises(ValidationError):
        create_trip(currency=currency)


def test_invalid_group_id():
    with pytest.raises(ValidationError):
        create_trip(group_id="invalid-uuid")


# Boundary validation tests

def test_minimum_capacity():
    assert create_trip(capacity=1).capacity == 1


def test_maximum_integer_capacity():
    assert create_trip(
        capacity=2147483647
    ).capacity == 2147483647


def test_unlimited_capacity():
    assert create_trip(capacity=None).capacity is None


def test_maximum_trip_name_length():
    assert len(create_trip(name="A" * 150).name) == 150


def test_same_day_trip():
    trip = create_trip(
        start_date="2027-02-12",
        end_date="2027-02-12",
    )
    assert trip.start_date == trip.end_date


def test_description_boundary():
    assert len(
        create_trip(description="A" * 5000).description
    ) == 5000


def test_description_exceeds_limit():
    with pytest.raises(ValidationError):
        create_trip(description="A" * 5001)


# Trip update validation

def test_update_trip_name():
    update = TripUpdate(name="Updated Golf Trip")
    assert update.name == "Updated Golf Trip"


def test_empty_update_rejected():
    with pytest.raises(ValidationError):
        TripUpdate()


def test_null_name_rejected():
    with pytest.raises(ValidationError):
        TripUpdate(name=None)


def test_null_currency_rejected():
    with pytest.raises(ValidationError):
        TripUpdate(currency=None)


def test_clear_optional_capacity():
    update = TripUpdate(capacity=None)
    assert update.model_dump(exclude_unset=True) == {
        "capacity": None
    }


def test_partial_update():
    update = TripUpdate(destination="Scotland")
    assert update.model_dump(exclude_unset=True) == {
        "destination": "Scotland"
    }


# Lifecycle validation

@pytest.mark.parametrize(
    "status",
    [
        "draft",
        "planning",
        "confirmed",
        "in_progress",
        "completed",
        "closed",
        "cancelled",
    ],
)
def test_valid_trip_status(status):
    assert TripStatusUpdate(status=status).status.value == status


def test_invalid_trip_status():
    with pytest.raises(ValidationError):
        TripStatusUpdate(status="unknown")


# Participant validation

@pytest.mark.parametrize(
    "role",
    [
        "organizer",
        "co_organizer",
        "financial_coordinator",
        "captain",
        "player",
        "guest",
        "spectator",
    ],
)
def test_valid_participant_roles(role):
    participant = TripParticipantCreate(
        user_id=USER_ID,
        role=role,
    )
    assert participant.role.value == role


def test_invalid_participant_role():
    with pytest.raises(ValidationError):
        TripParticipantCreate(
            user_id=USER_ID,
            role="administrator",
        )


def test_participant_role_update():
    update = TripParticipantRoleUpdate(role="captain")
    assert update.role.value == "captain"


# Invitation validation

def test_create_email_invitation():
    invitation = TripInvitationCreate(
        invited_email="player@example.com"
    )
    assert invitation.expires_in_hours == 72


def test_create_user_invitation():
    invitation = TripInvitationCreate(
        invited_user_id=USER_ID
    )
    assert invitation.invited_user_id == USER_ID


def test_invitation_without_target():
    with pytest.raises(ValidationError):
        TripInvitationCreate()


def test_invitation_with_multiple_targets():
    with pytest.raises(ValidationError):
        TripInvitationCreate(
            invited_user_id=USER_ID,
            invited_email="player@example.com",
        )


@pytest.mark.parametrize(
    "email",
    [
        "invalid-email",
        "@example.com",
        "player@",
        "player@example",
        "player@@example.com",
    ],
)
def test_invalid_invitation_email(email):
    with pytest.raises(ValidationError):
        TripInvitationCreate(invited_email=email)


@pytest.mark.parametrize("hours", [1, 168])
def test_valid_invitation_expiry(hours):
    invitation = TripInvitationCreate(
        invited_user_id=USER_ID,
        expires_in_hours=hours,
    )
    assert invitation.expires_in_hours == hours


@pytest.mark.parametrize("hours", [0, -1, 169, 2.5])
def test_invalid_invitation_expiry(hours):
    with pytest.raises(ValidationError):
        TripInvitationCreate(
            invited_user_id=USER_ID,
            expires_in_hours=hours,
        )


@pytest.mark.parametrize(
    "role",
    ["organizer", "co_organizer", "financial_coordinator", "captain"],
)
def test_privileged_invitation_role_rejected(role):
    with pytest.raises(ValidationError):
        TripInvitationCreate(
            invited_user_id=USER_ID,
            role=role,
        )


def test_valid_redemption_token():
    token = "a" * 43
    assert TripInvitationRedeem(token=token).token == token


@pytest.mark.parametrize("token", ["", "short", "a" * 513])
def test_invalid_redemption_token(token):
    with pytest.raises(ValidationError):
        TripInvitationRedeem(token=token)


# RSVP validation

@pytest.mark.parametrize(
    "status",
    ["interested", "confirmed", "declined"],
)
def test_valid_rsvp_response(status):
    assert TripRSVPUpdate(status=status).status == status


@pytest.mark.parametrize(
    "status",
    ["invited", "viewed", "waitlisted", "unknown"],
)
def test_invalid_direct_rsvp_response(status):
    with pytest.raises(ValidationError):
        TripRSVPUpdate(status=status)


# Security and response privacy

@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "closed"),
        ("is_active", False),
        ("created_by", str(USER_ID)),
        ("id", str(uuid4())),
    ],
)
def test_unauthorized_creation_fields_rejected(field, value):
    with pytest.raises(ValidationError):
        create_trip(**{field: value})


def test_token_hash_excluded_from_response():
    assert "token_hash" not in TripInvitationResponse.model_fields
    assert "token_hash" not in (
        TripInvitationCreatedResponse.model_fields
    )


def test_raw_token_excluded_from_normal_response():
    assert "invitation_token" not in (
        TripInvitationResponse.model_fields
    )


def test_raw_token_available_in_creation_response():
    assert "invitation_token" in (
        TripInvitationCreatedResponse.model_fields
    )


def test_invitation_recipient_privacy():
    fields = TripInvitationResponse.model_fields
    assert "invited_email" not in fields
    assert "invited_user_id" not in fields
