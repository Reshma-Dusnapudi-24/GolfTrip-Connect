"""A populated trip for module tests: every role plus twelve golfers."""

from datetime import date, timedelta
from uuid import UUID, uuid4

import pytest

from app.core.security import create_access_token
from app.database.models import Group, GroupMembership, Trip, TripParticipant, User
from trip_api_fixtures import trip_api_client  # noqa: F401

ROLES = {"org": "organizer", "co": "co_organizer", "fin": "financial_coordinator", "cap": "captain",
         "guest": "guest", "spec": "spectator", **{f"p{i}": "player" for i in range(1, 9)}}
GOLFERS = [name for name, role in ROLES.items() if role not in ("guest", "spectator")]


class World:
    def __init__(self, client, db):
        self.client, self.db, self.users, self.parts = client, db, {}, {}
        tag = uuid4().hex
        for name in [*ROLES, "outsider"]:
            user = User(email=f"{name}-{tag}@example.com", password_hash="x", first_name=name.title(),
                        last_name="Golfer", time_zone="UTC", is_active=True, is_email_verified=True)
            db.add(user)
            self.users[name] = user
        db.flush()
        self.group = Group(name=f"World {tag}", created_by=self.users["org"].id, is_active=True)
        db.add(self.group)
        db.flush()
        for name in GOLFERS:
            role = ROLES[name] if ROLES[name] in ("organizer", "co_organizer") else "player"
            db.add(GroupMembership(group_id=self.group.id, user_id=self.users[name].id, role=role, is_active=True))
        start = date.today() + timedelta(days=60)
        self.trip_row = Trip(group_id=self.group.id, name="Pinehurst 2027", created_by=self.users["org"].id,
                             start_date=start, end_date=start + timedelta(days=3), destination="Pinehurst",
                             currency="USD", status="planning", is_active=True)
        db.add(self.trip_row)
        db.flush()
        for name, role in ROLES.items():
            part = TripParticipant(trip_id=self.trip_row.id, user_id=self.users[name].id, role=role,
                                   rsvp_status="confirmed", is_active=True)
            db.add(part)
            self.parts[name] = part
        db.commit()
        self.trip = f"/api/trips/{self.trip_row.id}"
        self.trip_id: UUID = self.trip_row.id

    def pid(self, name):
        return str(self.parts[name].id)

    def call(self, method, who, url, expect=None, **kw):
        headers = {"Authorization": f"Bearer {create_access_token(self.users[who].id)}", **kw.pop("headers", {})}
        response = self.client.request(method, url if url.startswith("/api") else self.trip + url, headers=headers, **kw)
        if expect is not None:
            assert response.status_code == expect, f"{method} {url} as {who}: {response.status_code} {response.text}"
        return response

    def get(self, who, url, expect=200, **kw):
        return self.call("GET", who, url, expect, **kw).json()

    def post(self, who, url, body=None, expect=None):
        response = self.call("POST", who, url, expect, json=body)
        if expect is None:
            assert response.status_code < 300, f"POST {url} as {who}: {response.status_code} {response.text}"
        return response.json() if response.content else None


@pytest.fixture
def world(trip_api_client, integration_db):  # noqa: F811
    return World(trip_api_client, integration_db)
