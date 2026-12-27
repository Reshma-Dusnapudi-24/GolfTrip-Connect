import re

from datetime import timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from fastapi import HTTPException

from app.modules.trips.invitation_service import (
    utc_now,
    generate_invitation_token,
    hash_invitation_token,
    validate_invitation,
    validate_invitation_recipient,
)

from app.modules.trips.schemas import (
    TripInvitationResponse,
    TripInvitationCreatedResponse,
)


@pytest.fixture
def user():

    return SimpleNamespace(
        id=uuid4(),
        email="player@example.com",
        is_active=True,
        is_email_verified=True,
    )


@pytest.fixture
def invitation(user):

    return SimpleNamespace(
        invited_user_id=user.id,
        invited_email=None,
        role="player",
        revoked_at=None,
        redeemed_at=None,
        expires_at=utc_now() + timedelta(hours=72),
    )


def assert_denied(function, *args):

    with pytest.raises(HTTPException) as exc:
        function(*args)

    assert exc.value.status_code == 403


def test_token_minimum_length():

    token = generate_invitation_token()

    assert len(token) >= 43


def test_token_url_safe():

    token = generate_invitation_token()

    assert re.fullmatch(
        r"[A-Za-z0-9_-]+",
        token,
    )


def test_token_uniqueness():

    tokens = {
        generate_invitation_token()
        for _ in range(1000)
    }

    assert len(tokens) == 1000


def test_hash_length():

    token = generate_invitation_token()

    assert len(hash_invitation_token(token)) == 64


def test_hash_deterministic():

    token = generate_invitation_token()

    assert (
        hash_invitation_token(token)
        == hash_invitation_token(token)
    )


def test_hash_differs_from_raw_token():

    token = generate_invitation_token()

    assert hash_invitation_token(token) != token


def test_different_tokens_have_different_hashes():

    assert (
        hash_invitation_token("token-one")
        != hash_invitation_token("token-two")
    )


def test_valid_invitation(invitation):

    validate_invitation(invitation)


def test_missing_invitation():

    assert_denied(validate_invitation, None)


def test_expired_invitation(invitation):

    invitation.expires_at = (
        utc_now() - timedelta(seconds=1)
    )

    assert_denied(
        validate_invitation,
        invitation,
    )


def test_expiration_boundary(invitation):

    now = utc_now()

    invitation.expires_at = now

    assert_denied(
        validate_invitation,
        invitation,
        now,
    )


def test_revoked_invitation(invitation):

    invitation.revoked_at = utc_now()

    assert_denied(
        validate_invitation,
        invitation,
    )


def test_redeemed_invitation(invitation):

    invitation.redeemed_at = utc_now()

    assert_denied(
        validate_invitation,
        invitation,
    )


@pytest.mark.parametrize(
    "role",
    ["player", "guest", "spectator"],
)
def test_allowed_invitation_roles(invitation, role):

    invitation.role = role

    validate_invitation(invitation)


@pytest.mark.parametrize(
    "role",
    [
        "organizer",
        "co_organizer",
        "financial_coordinator",
        "captain",
        "administrator",
    ],
)
def test_privileged_invitation_roles_rejected(
    invitation,
    role,
):

    invitation.role = role

    assert_denied(
        validate_invitation,
        invitation,
    )


def test_correct_user_recipient(invitation, user):

    validate_invitation_recipient(
        invitation,
        user,
    )


def test_wrong_user_recipient(invitation, user):

    user.id = uuid4()

    assert_denied(
        validate_invitation_recipient,
        invitation,
        user,
    )


def test_inactive_user(invitation, user):

    user.is_active = False

    assert_denied(
        validate_invitation_recipient,
        invitation,
        user,
    )


def test_verified_email_recipient(invitation, user):

    invitation.invited_user_id = None
    invitation.invited_email = user.email

    validate_invitation_recipient(
        invitation,
        user,
    )


def test_email_case_normalization(invitation, user):

    invitation.invited_user_id = None
    invitation.invited_email = "PLAYER@EXAMPLE.COM"

    validate_invitation_recipient(
        invitation,
        user,
    )


def test_wrong_email_recipient(invitation, user):

    invitation.invited_user_id = None
    invitation.invited_email = "another@example.com"

    assert_denied(
        validate_invitation_recipient,
        invitation,
        user,
    )


def test_unverified_email_rejected(invitation, user):

    invitation.invited_user_id = None
    invitation.invited_email = user.email

    user.is_email_verified = False

    assert_denied(
        validate_invitation_recipient,
        invitation,
        user,
    )


def test_missing_recipient_rejected(invitation, user):

    invitation.invited_user_id = None
    invitation.invited_email = None

    assert_denied(
        validate_invitation_recipient,
        invitation,
        user,
    )


def test_ambiguous_recipient_rejected(invitation, user):

    invitation.invited_email = user.email

    assert_denied(
        validate_invitation_recipient,
        invitation,
        user,
    )


def test_token_hash_not_exposed():

    assert (
        "token_hash"
        not in TripInvitationResponse.model_fields
    )


def test_raw_token_not_exposed_in_normal_response():

    assert (
        "invitation_token"
        not in TripInvitationResponse.model_fields
    )


def test_raw_token_available_at_creation():

    assert (
        "invitation_token"
        in TripInvitationCreatedResponse.model_fields
    )


def test_creation_response_does_not_expose_hash():

    assert (
        "token_hash"
        not in TripInvitationCreatedResponse.model_fields
    )
