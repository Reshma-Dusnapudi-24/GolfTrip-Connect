from datetime import timedelta
from hashlib import sha256
from uuid import UUID

import pytest

from sqlalchemy import select, func

from app.database.models import (
    TripInvitation,
    TripParticipant,
    TripRSVPHistory,
)

from app.modules.trips import invitation_service

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
    trip_api_payload,
    api_trip,
)


BASE = "/api/trips"

PUBLIC_FIELDS = {
    "id",
    "trip_id",
    "role",
    "expires_at",
    "viewed_at",
    "redeemed_at",
    "revoked_at",
    "created_at",
}


def check_status(response, expected):

    assert response.status_code == expected, (
        f"Expected {expected}, "
        f"received {response.status_code}"
    )


@pytest.fixture
def invitation_context(
    trip_api_client,
    auth_headers,
    test_users,
    api_trip,
):

    return {
        "client": trip_api_client,
        "trip_id": api_trip["id"],
        "organizer": auth_headers(
            test_users.organizer.id
        ),
        "recipient": auth_headers(
            test_users.guest.id
        ),
        "recipient_id": test_users.guest.id,
        "recipient_email": test_users.guest.email,
        "organizer_id": test_users.organizer.id,
    }


def create_invitation(ctx, payload=None):

    if payload is None:

        payload = {
            "invited_user_id": str(
                ctx["recipient_id"]
            ),
            "role": "player",
            "expires_in_hours": 72,
        }

    response = ctx["client"].post(
        f"{BASE}/{ctx['trip_id']}/invitations",
        headers=ctx["organizer"],
        json=payload,
    )

    check_status(response, 201)

    return response


def use_token(ctx, token, operation, headers=None):

    return ctx["client"].post(
        f"{BASE}/invitations/{operation}",
        headers=(
            ctx["recipient"]
            if headers is None
            else headers
        ),
        json={"token": token},
    )


def revoke(ctx, invitation_id):

    return ctx["client"].delete(
        f"{BASE}/{ctx['trip_id']}/invitations/"
        f"{invitation_id}",
        headers=ctx["organizer"],
    )


def get_stored_invitation(db, invitation_id):

    db.expire_all()

    return db.get(
        TripInvitation,
        UUID(invitation_id),
    )


def participant_count(db, ctx):

    return db.scalar(
        select(func.count())
        .select_from(TripParticipant)
        .where(
            TripParticipant.trip_id
            == UUID(ctx["trip_id"]),
            TripParticipant.user_id
            == ctx["recipient_id"],
        )
    )


def test_token_stored_as_hash(
    invitation_context,
    integration_db,
):

    ctx = invitation_context

    result = create_invitation(ctx).json()

    stored = get_stored_invitation(
        integration_db,
        result["id"],
    )

    token = result["invitation_token"]

    expected_hash = sha256(
        token.encode("utf-8")
    ).hexdigest()

    assert stored.token_hash == expected_hash
    assert stored.token_hash != token
    assert len(stored.token_hash) == 64


def test_creation_response_privacy(
    invitation_context,
):

    response = create_invitation(
        invitation_context
    )

    result = response.json()

    assert set(result) == (
        PUBLIC_FIELDS | {"invitation_token"}
    )

    assert len(result["invitation_token"]) >= 43


def test_list_response_privacy(
    invitation_context,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    response = ctx["client"].get(
        f"{BASE}/{ctx['trip_id']}/invitations",
        headers=ctx["organizer"],
    )

    check_status(response, 200)

    result = response.json()

    assert len(result) == 1
    assert set(result[0]) == PUBLIC_FIELDS

    assert (
        created["invitation_token"]
        not in response.text
    )


@pytest.mark.parametrize(
    "operation",
    ["create", "list", "view", "redeem"],
)
def test_sensitive_response_no_store(
    invitation_context,
    operation,
):

    ctx = invitation_context

    created = create_invitation(ctx)

    token = created.json()["invitation_token"]

    if operation == "create":

        response = created

    elif operation == "list":

        response = ctx["client"].get(
            f"{BASE}/{ctx['trip_id']}/invitations",
            headers=ctx["organizer"],
        )

        check_status(response, 200)

    else:

        response = use_token(
            ctx,
            token,
            operation,
        )

        check_status(response, 200)

    assert (
        "no-store"
        in response.headers.get(
            "Cache-Control", ""
        ).lower()
    )


@pytest.mark.parametrize(
    "operation",
    ["view", "redeem"],
)
def test_expired_invitation_rejected(
    invitation_context,
    integration_db,
    monkeypatch,
    operation,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    stored = get_stored_invitation(
        integration_db,
        created["id"],
    )

    future = (
        stored.expires_at
        + timedelta(seconds=1)
    )

    monkeypatch.setattr(
        invitation_service,
        "utc_now",
        lambda: future,
    )

    response = use_token(
        ctx,
        created["invitation_token"],
        operation,
    )

    check_status(response, 403)

    assert participant_count(
        integration_db, ctx
    ) == 0


@pytest.mark.parametrize(
    "operation",
    ["view", "redeem"],
)
def test_revoked_invitation_rejected(
    invitation_context,
    integration_db,
    operation,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    response = revoke(ctx, created["id"])

    check_status(response, 200)

    assert response.json()["revoked_at"]

    response = use_token(
        ctx,
        created["invitation_token"],
        operation,
    )

    check_status(response, 403)

    assert participant_count(
        integration_db, ctx
    ) == 0


@pytest.mark.parametrize(
    "operation",
    ["view", "redeem"],
)
def test_tampered_token_rejected(
    invitation_context,
    integration_db,
    operation,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    token = created["invitation_token"]

    replacement = (
        "A" if token[0] != "A" else "B"
    )

    tampered = replacement + token[1:]

    response = use_token(
        ctx,
        tampered,
        operation,
    )

    check_status(response, 403)

    assert tampered not in response.text

    assert participant_count(
        integration_db, ctx
    ) == 0


@pytest.mark.parametrize(
    "operation",
    ["view", "redeem"],
)
def test_wrong_recipient_rejected(
    invitation_context,
    auth_headers,
    test_users,
    integration_db,
    operation,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    response = use_token(
        ctx,
        created["invitation_token"],
        operation,
        auth_headers(test_users.outsider.id),
    )

    check_status(response, 403)

    stored = get_stored_invitation(
        integration_db,
        created["id"],
    )

    assert stored.viewed_at is None
    assert stored.redeemed_at is None


def test_verified_email_invitation(
    invitation_context,
    integration_db,
):

    ctx = invitation_context

    created = create_invitation(
        ctx,
        {
            "invited_email":
                ctx["recipient_email"].upper(),
            "role": "player",
        },
    ).json()

    stored = get_stored_invitation(
        integration_db,
        created["id"],
    )

    assert stored.invited_email == (
        ctx["recipient_email"].casefold()
    )

    response = use_token(
        ctx,
        created["invitation_token"],
        "redeem",
    )

    check_status(response, 200)

    assert response.json()["user_id"] == str(
        ctx["recipient_id"]
    )


@pytest.mark.parametrize(
    "operation",
    ["view", "redeem"],
)
def test_unverified_email_rejected(
    invitation_context,
    auth_headers,
    test_users,
    operation,
):

    ctx = invitation_context

    created = create_invitation(
        ctx,
        {
            "invited_email":
                test_users.outsider.email,
            "role": "player",
        },
    ).json()

    response = use_token(
        ctx,
        created["invitation_token"],
        operation,
        auth_headers(test_users.outsider.id),
    )

    check_status(response, 403)


def test_inactive_recipient_rejected(
    invitation_context,
    integration_db,
    test_users,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    test_users.guest.is_active = False

    integration_db.commit()

    response = use_token(
        ctx,
        created["invitation_token"],
        "redeem",
    )

    check_status(response, 401)

    stored = get_stored_invitation(
        integration_db,
        created["id"],
    )

    assert stored.redeemed_at is None


@pytest.mark.parametrize(
    "target_type",
    ["user", "email"],
)
def test_replacement_revokes_old_invitation(
    invitation_context,
    integration_db,
    target_type,
):

    ctx = invitation_context

    if target_type == "user":

        payload = {
            "invited_user_id": str(
                ctx["recipient_id"]
            ),
        }

    else:

        payload = {
            "invited_email":
                ctx["recipient_email"],
        }

    first = create_invitation(
        ctx, payload
    ).json()

    if target_type == "email":

        payload["invited_email"] = (
            payload["invited_email"].upper()
        )

    second = create_invitation(
        ctx, payload
    ).json()

    assert first["id"] != second["id"]

    assert first["invitation_token"] != (
        second["invitation_token"]
    )

    stored = get_stored_invitation(
        integration_db,
        first["id"],
    )

    assert stored.revoked_at is not None

    response = use_token(
        ctx,
        first["invitation_token"],
        "redeem",
    )

    check_status(response, 403)

    response = use_token(
        ctx,
        second["invitation_token"],
        "redeem",
    )

    check_status(response, 200)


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
def test_privileged_role_injection_rejected(
    invitation_context,
    role,
):

    ctx = invitation_context

    response = ctx["client"].post(
        f"{BASE}/{ctx['trip_id']}/invitations",
        headers=ctx["organizer"],
        json={
            "invited_user_id": str(
                ctx["recipient_id"]
            ),
            "role": role,
        },
    )

    check_status(response, 422)


def test_repeated_view_preserves_timestamp(
    invitation_context,
    integration_db,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    token = created["invitation_token"]

    first = use_token(ctx, token, "view")
    second = use_token(ctx, token, "view")

    check_status(first, 200)
    check_status(second, 200)

    assert first.json()["viewed_at"]

    assert first.json()["viewed_at"] == (
        second.json()["viewed_at"]
    )

    assert participant_count(
        integration_db, ctx
    ) == 0


def test_single_use_redemption(
    invitation_context,
    integration_db,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    token = created["invitation_token"]

    first = use_token(ctx, token, "redeem")
    second = use_token(ctx, token, "redeem")

    check_status(first, 200)
    check_status(second, 403)

    assert participant_count(
        integration_db, ctx
    ) == 1


def test_redeemed_invitation_cannot_be_revoked(
    invitation_context,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    response = use_token(
        ctx,
        created["invitation_token"],
        "redeem",
    )

    check_status(response, 200)

    response = revoke(ctx, created["id"])

    check_status(response, 409)


def test_repeated_revocation_is_idempotent(
    invitation_context,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    first = revoke(ctx, created["id"])
    second = revoke(ctx, created["id"])

    check_status(first, 200)
    check_status(second, 200)

    assert first.json()["revoked_at"]

    assert first.json()["revoked_at"] == (
        second.json()["revoked_at"]
    )


def test_redemption_preserves_rsvp_history(
    invitation_context,
    integration_db,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    response = use_token(
        ctx,
        created["invitation_token"],
        "redeem",
    )

    check_status(response, 200)

    participant_id = UUID(
        response.json()["id"]
    )

    integration_db.expire_all()

    history = integration_db.scalars(
        select(TripRSVPHistory).where(
            TripRSVPHistory.participant_id
            == participant_id
        )
    ).all()

    assert len(history) == 2

    transitions = {
        (
            item.previous_status,
            item.new_status,
            item.changed_by,
        )
        for item in history
    }

    assert (
        None,
        "invited",
        ctx["organizer_id"],
    ) in transitions

    assert (
        "invited",
        "viewed",
        ctx["recipient_id"],
    ) in transitions

    stored = get_stored_invitation(
        integration_db,
        created["id"],
    )

    assert stored.redeemed_at is not None

    assert stored.redeemed_by == (
        ctx["recipient_id"]
    )


def test_invitation_cannot_restore_removed_user(
    invitation_context,
    integration_db,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    response = ctx["client"].post(
        f"{BASE}/{ctx['trip_id']}/participants",
        headers=ctx["organizer"],
        json={
            "user_id": str(ctx["recipient_id"]),
            "role": "player",
        },
    )

    check_status(response, 201)

    participant_id = response.json()["id"]

    response = ctx["client"].delete(
        f"{BASE}/{ctx['trip_id']}/participants/"
        f"{participant_id}",
        headers=ctx["organizer"],
    )

    check_status(response, 200)

    response = use_token(
        ctx,
        created["invitation_token"],
        "redeem",
    )

    check_status(response, 403)

    integration_db.expire_all()

    participant = integration_db.get(
        TripParticipant,
        UUID(participant_id),
    )

    assert participant.is_active is False

    assert participant_count(
        integration_db, ctx
    ) == 1


def test_removed_issuer_invalidates_invitation(
    invitation_context,
    auth_headers,
    test_users,
):

    ctx = invitation_context

    response = ctx["client"].post(
        f"{BASE}/{ctx['trip_id']}/participants",
        headers=ctx["organizer"],
        json={
            "user_id": str(
                test_users.co_organizer.id
            ),
            "role": "co_organizer",
        },
    )

    check_status(response, 201)

    issuer_id = response.json()["id"]

    response = ctx["client"].post(
        f"{BASE}/{ctx['trip_id']}/invitations",
        headers=auth_headers(
            test_users.co_organizer.id
        ),
        json={
            "invited_user_id": str(
                ctx["recipient_id"]
            ),
        },
    )

    check_status(response, 201)

    token = response.json()["invitation_token"]

    response = ctx["client"].delete(
        f"{BASE}/{ctx['trip_id']}/participants/"
        f"{issuer_id}",
        headers=ctx["organizer"],
    )

    check_status(response, 200)

    response = use_token(
        ctx, token, "redeem"
    )

    check_status(response, 403)


def test_invitation_error_does_not_expose_token(
    invitation_context,
):

    ctx = invitation_context

    created = create_invitation(ctx).json()

    token = created["invitation_token"]

    response = revoke(ctx, created["id"])

    check_status(response, 200)

    response = use_token(
        ctx, token, "redeem"
    )

    check_status(response, 403)

    assert token not in response.text

    assert sha256(
        token.encode("utf-8")
    ).hexdigest() not in response.text
