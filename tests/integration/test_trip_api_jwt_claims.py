from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    JWT_ISSUER,
    JWT_AUDIENCE,
    create_access_token,
)

from trip_api_fixtures import (
    trip_api_client,
    auth_headers,
)


BASE = "/api/trips"


def build_payload(user_id):

    now = datetime.now(timezone.utc)

    return {
        "sub": str(user_id),
        "iat": now - timedelta(seconds=5),
        "exp": now + timedelta(minutes=10),
        "jti": str(uuid4()),
        "iss": JWT_ISSUER,
        "aud": JWT_AUDIENCE,
        "type": "access",
    }


def sign_payload(payload):

    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )


def request_with_token(client, token):

    return client.get(
        BASE,
        headers={
            "Authorization": f"Bearer {token}"
        },
    )


def assert_unauthorized(response):

    assert response.status_code == 401

    assert response.json() == {
        "detail": "Invalid or expired authentication token"
    }

    assert response.headers.get(
        "WWW-Authenticate"
    ) == "Bearer"


def test_valid_signed_token(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    token = sign_payload(payload)

    response = request_with_token(
        trip_api_client,
        token,
    )

    assert response.status_code == 200


def test_expired_token_rejected(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    now = datetime.now(timezone.utc)

    payload["iat"] = now - timedelta(hours=2)
    payload["exp"] = now - timedelta(hours=1)

    token = sign_payload(payload)

    response = request_with_token(
        trip_api_client,
        token,
    )

    assert_unauthorized(response)


def test_future_issued_token_rejected(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    now = datetime.now(timezone.utc)

    payload["iat"] = now + timedelta(minutes=5)
    payload["exp"] = now + timedelta(minutes=15)

    response = request_with_token(
        trip_api_client,
        sign_payload(payload),
    )

    assert_unauthorized(response)


@pytest.mark.parametrize(
    "claim",
    [
        "sub",
        "iat",
        "exp",
        "jti",
        "iss",
        "aud",
        "type",
    ],
)
def test_missing_mandatory_claim_rejected(
    trip_api_client,
    test_users,
    claim,
):

    payload = build_payload(
        test_users.organizer.id
    )

    del payload[claim]

    response = request_with_token(
        trip_api_client,
        sign_payload(payload),
    )

    assert_unauthorized(response)


@pytest.mark.parametrize(
    "claim,value",
    [
        ("sub", "invalid-uuid"),
        ("sub", ""),
        ("sub", 12345),
        ("iss", "untrusted-issuer"),
        ("aud", "untrusted-audience"),
        ("type", "refresh"),
        ("type", "invalid"),
        ("type", ""),
        ("iat", "invalid-timestamp"),
        ("exp", "invalid-timestamp"),
        ("jti", 12345),
    ],
)
def test_invalid_signed_claim_rejected(
    trip_api_client,
    test_users,
    claim,
    value,
):

    payload = build_payload(
        test_users.organizer.id
    )

    payload[claim] = value

    response = request_with_token(
        trip_api_client,
        sign_payload(payload),
    )

    assert_unauthorized(response)


def test_unsigned_token_rejected(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    token = jwt.encode(
        payload,
        key="",
        algorithm="none",
    )

    response = request_with_token(
        trip_api_client,
        token,
    )

    assert_unauthorized(response)


def test_unsupported_algorithm_rejected(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    alternate_algorithm = (
        "HS512"
        if settings.JWT_ALGORITHM != "HS512"
        else "HS256"
    )

    token = jwt.encode(
        payload,
        "synthetic-test-signing-key-" * 4,
        algorithm=alternate_algorithm,
    )

    response = request_with_token(
        trip_api_client,
        token,
    )

    assert_unauthorized(response)


def test_wrong_signing_key_rejected(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    wrong_key = uuid4().hex + uuid4().hex

    token = jwt.encode(
        payload,
        wrong_key,
        algorithm=settings.JWT_ALGORITHM,
    )

    response = request_with_token(
        trip_api_client,
        token,
    )

    assert_unauthorized(response)


def test_future_not_before_claim_rejected(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    payload["nbf"] = (
        datetime.now(timezone.utc)
        + timedelta(minutes=5)
    )

    response = request_with_token(
        trip_api_client,
        sign_payload(payload),
    )

    assert_unauthorized(response)


def test_unique_token_identifiers(test_users):

    first_token = create_access_token(
        test_users.organizer.id
    )

    second_token = create_access_token(
        test_users.organizer.id
    )

    first_payload = jwt.decode(
        first_token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
    )

    second_payload = jwt.decode(
        second_token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        issuer=JWT_ISSUER,
        audience=JWT_AUDIENCE,
    )

    assert first_payload["jti"]
    assert second_payload["jti"]

    assert (
        first_payload["jti"]
        != second_payload["jti"]
    )


def test_expired_token_not_exposed(
    trip_api_client,
    test_users,
):

    payload = build_payload(
        test_users.organizer.id
    )

    now = datetime.now(timezone.utc)

    payload["iat"] = now - timedelta(hours=2)
    payload["exp"] = now - timedelta(hours=1)

    token = sign_payload(payload)

    response = request_with_token(
        trip_api_client,
        token,
    )

    assert_unauthorized(response)

    assert token not in response.text
    assert str(test_users.organizer.id) not in response.text


def test_valid_token_after_invalid_attempt(
    trip_api_client,
    auth_headers,
    test_users,
):

    invalid_response = request_with_token(
        trip_api_client,
        "invalid-token",
    )

    assert_unauthorized(invalid_response)

    valid_response = trip_api_client.get(
        BASE,
        headers=auth_headers(
            test_users.organizer.id
        ),
    )

    assert valid_response.status_code == 200
