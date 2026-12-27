"""Step 0: audit trail, sessions, verification, throttling, outbox and role defects."""

import re
from uuid import uuid4

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from app.core.api import utc_now
from app.core.config import settings
from app.modules.audit import service as audit
from app.modules.audit.models import AuditEvent
from app.modules.identity.models import User
from app.modules.identity.sessions import throttle
from app.modules.notifications import email
from app.modules.notifications.models import Notification, OutboxEvent
from app.modules.notifications.service import notify
from app.workers.runner import process_outbox
from trip_api_fixtures import api_trip, auth_headers, trip_api_client, trip_api_payload  # noqa: F401

PASSWORD = "correct horse battery staple"


@pytest.fixture
def client(trip_api_client):
    # https: the session cookie is Secure outside development.
    trip_api_client.base_url = "https://testserver"
    return trip_api_client


@pytest.fixture
def account(client):
    address = f"golfer-{uuid4().hex}@example.com"
    response = client.post("/api/auth/register", json={
        "email": address, "password": PASSWORD, "first_name": "Golf", "last_name": "Er"})
    assert response.status_code == 201, response.text
    return address


def login(client, address, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": address, "password": password})


def test_session_survives_reload_and_ends_on_logout(client, account):
    response = login(client, account)
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie and "samesite=strict" in cookie.lower()
    refreshed = client.post("/api/auth/refresh")
    assert refreshed.status_code == 200 and refreshed.json()["user"]["email"] == account
    old = client.cookies["golftrip_session"]
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.clear()
    assert client.post("/api/auth/refresh").status_code == 401
    client.cookies.set("golftrip_session", old, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401  # revoked on the server too


def test_email_verification_token_travels_only_by_mail(client, account, integration_db):
    event = integration_db.scalars(select(OutboxEvent).where(OutboxEvent.topic == "email")).all()
    body = next(e.payload["body"] for e in event if e.payload["to"] == account)
    token = re.search(r"token=(\S+)", body).group(1)
    assert client.post("/api/auth/verify-email", json={"token": "x" * 40}).status_code == 400
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 204
    assert client.post("/api/auth/verify-email", json={"token": token}).status_code == 400
    user = integration_db.scalar(select(User).where(User.email == account))
    integration_db.refresh(user)
    assert user.is_email_verified


def test_login_is_throttled_per_account(client, account):
    for _ in range(settings.LOGIN_MAX_FAILURES):
        assert login(client, account, "wrong password").status_code == 401
    assert login(client, account).status_code == 429
    throttle.reset(f"testclient|{account}")
    assert login(client, account).status_code == 200


def test_audit_is_append_only_and_tamper_evident(client, api_trip, integration_db):
    scope = f"trip:{api_trip['id']}"
    audit.record(integration_db, None, "test.event", "test", 1, trip_id=api_trip["id"], data={"n": 1})
    assert audit.verify_chain(integration_db, scope) == {"valid": True, "events": 2, "broken_at": None}
    for statement in ("UPDATE audit_events SET reason = 'x'", "DELETE FROM audit_events"):
        with pytest.raises(DBAPIError, match="append-only"), integration_db.begin_nested():
            integration_db.execute(text(statement))
    # Even someone who disables the trigger is detected by the hash chain.
    integration_db.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_append_only"))
    integration_db.execute(text("UPDATE audit_events SET reason = 'edited' WHERE scope = :s"), {"s": scope})
    integration_db.expire_all()
    assert audit.verify_chain(integration_db, scope)["valid"] is False


def test_status_change_reason_is_persisted(client, api_trip, auth_headers, test_users, integration_db):
    response = client.patch(f"/api/trips/{api_trip['id']}/status", json={"status": "planning", "reason": "Dates agreed"},
                            headers=auth_headers(test_users.organizer.id))
    assert response.status_code == 200, response.text
    event = integration_db.scalar(select(AuditEvent).where(AuditEvent.action == "trip.status_changed"))
    assert event.reason == "Dates agreed" and event.data == {"from": "draft", "to": "planning"}


def test_organizer_can_rsvp(client, api_trip, auth_headers, test_users):
    url, headers = f"/api/trips/{api_trip['id']}/rsvp", auth_headers(test_users.organizer.id)
    assert client.get(url, headers=headers).json()["role"] == "organizer"
    assert client.patch(url, json={"status": "interested"}, headers=headers).json()["rsvp_status"] == "interested"


@pytest.fixture
def empty_queue(integration_db):
    """Other suites commit real rows. Set them aside inside this test's transaction, which is rolled back."""
    integration_db.execute(update(OutboxEvent).where(OutboxEvent.processed_at.is_(None)).values(processed_at=utc_now()))


def test_outbox_delivers_once_and_only_to_the_recipient(client, integration_db, test_users, auth_headers, empty_queue):
    for _ in range(2):
        notify(integration_db, [test_users.player_a.id], "test", "Hello", "Body", dedupe="same")
    process_outbox(integration_db)
    process_outbox(integration_db)
    rows = integration_db.scalars(select(Notification).where(Notification.user_id == test_users.player_a.id)).all()
    assert len(rows) == 1
    mine = client.get("/api/notifications", headers=auth_headers(test_users.player_a.id)).json()
    assert mine["unread"] == 1
    other = auth_headers(test_users.player_b.id)
    assert client.get("/api/notifications", headers=other).json()["items"] == []
    assert client.post(f"/api/notifications/{rows[0].id}/read", headers=other).status_code == 403


def test_failed_delivery_is_retried_not_lost(integration_db, test_users, monkeypatch, empty_queue):
    notify(integration_db, [test_users.player_a.id], "test", "Hello", "Body")

    def broken(*_):
        raise OSError("mail server down")

    monkeypatch.setattr(email, "send", broken)
    process_outbox(integration_db)
    assert not integration_db.scalars(select(Notification)).all()
    monkeypatch.undo()
    process_outbox(integration_db)
    assert len(integration_db.scalars(select(Notification)).all()) == 1


def test_history_tables_refuse_truncate(integration_db):
    """Every table with an append-only row trigger must also refuse TRUNCATE."""
    from sqlalchemy import text as sql
    from sqlalchemy.exc import DBAPIError
    tables = set(integration_db.scalars(sql(
        "select c.relname from pg_trigger t join pg_class c on c.oid = t.tgrelid join pg_proc p on p.oid = t.tgfoid "
        "where p.proname = 'reject_mutation'")))
    assert len(tables) >= 16
    for table in sorted(tables):
        with pytest.raises(DBAPIError, match="append-only"), integration_db.begin_nested():
            integration_db.execute(sql(f"TRUNCATE {table} CASCADE"))
