"""All eight roles against the operations that matter, and every route against strangers.

Expected access is written out here by hand from the personas and business rules, not read from the
permission table it is meant to check.
"""

import re
from uuid import uuid4

import pytest

from app.main import app
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401

ORG, CO, FIN, CAP, PLAYER, GUEST, SPEC, OPS = "org", "co", "fin", "cap", "p1", "guest", "spec", "ops"
EVERYONE = (ORG, CO, FIN, CAP, PLAYER, GUEST, SPEC, OPS)
GOLFERS = {ORG, CO, FIN, CAP, PLAYER}
MONEY = {ORG, FIN}
PLANNERS = {ORG, CO}

# name: (method, url, body, who may)
MATRIX = {
    "see the trip": ("GET", "", None, GOLFERS | {GUEST}),
    "see the roster": ("GET", "/roster", None, GOLFERS | {GUEST}),
    "change trip details": ("PATCH", "", {"name": "Renamed"}, PLANNERS),
    "add people": ("POST", "/participants:bulk", {"user_ids": [str(uuid4())]}, PLANNERS),
    "change roles": ("PATCH", "/participants/{p1}/role", {"role": "captain"}, {ORG}),
    "see decisions": ("GET", "/decisions", None, GOLFERS),
    "start a decision": ("POST", "/decisions", {"title": "Where?", "deadline": "2029-01-01T00:00:00Z", "time_zone": "UTC"}, PLANNERS),
    "see the itinerary": ("GET", "/itinerary", None, GOLFERS),
    "edit the itinerary": ("POST", "/itinerary", {"kind": "meal", "title": "Dinner", "starts_at": "2029-01-01T19:00:00Z", "time_zone": "UTC"}, PLANNERS),
    "add a room": ("POST", "/resources", {"kind": "room", "place": "Lodge", "name": "101", "room_type": "shared", "capacity": 2}, PLANNERS),
    "see own travel": ("GET", "/travel/me", None, GOLFERS),
    "see everyone's travel": ("GET", "/travel", None, PLANNERS),
    "see own money": ("GET", "/finance/me", None, GOLFERS),
    "see everyone's money": ("GET", "/finance", None, MONEY),
    "record a cost": ("POST", "/cost-commitments", {"vendor": "Lodge", "description": "Rooms", "category": "lodging", "amount": "10.00",
                                                    "balance_due": "2029-01-01"}, MONEY),
    "export the books": ("GET", "/finance/export", None, MONEY),
    "set up a course": ("POST", "/courses", {"name": "Nine", "source": "Card", "holes": [
        {"number": i + 1, "par": 4, "stroke_index": i + 1} for i in range(9)], "tees": [{"name": "White", "rating": "36.0", "slope": 113}]}, PLANNERS),
    "see the leaderboard": ("GET", "/leaderboard", None, GOLFERS | {GUEST, SPEC}),
    "see the history": ("GET", "/audit", None, {ORG}),
    "support health screen": ("GET", "/api/operations/health", None, {OPS}),
}


@pytest.mark.parametrize("operation", list(MATRIX))
def test_each_role_gets_exactly_the_access_it_should(world, operation):  # noqa: F811
    world.users["outsider"].platform_role = "operations"  # support staff are on no trip
    world.db.commit()
    world.users[OPS] = world.users["outsider"]
    method, url, body, allowed = MATRIX[operation]
    url = url.replace("{p1}", world.pid("p1"))
    outcome = {}
    for who in EVERYONE:
        savepoint = world.db.begin_nested()
        status = world.call(method, who, url, json=body).status_code
        if savepoint.is_active:
            savepoint.rollback()
        outcome[who] = status
    assert {who for who, status in outcome.items() if status != 403} == allowed, outcome


OPEN = {"/", "/api/health", "/api/db/health", "/api/ai/health", "/api/auth/register", "/api/auth/login", "/api/auth/refresh",
        "/api/auth/logout", "/api/auth/verify-email"}


def routes():
    for path, operations in app.openapi()["paths"].items():
        for method in operations:
            if path not in OPEN:
                yield method.upper(), path


def filled(world, path):  # noqa: F811
    ids = {"trip_id": str(world.trip_id), "group_id": str(world.group.id), "user_id": str(world.users["p1"].id)}
    return re.sub(r"\{(\w+)\}", lambda m: ids.get(m.group(1), "pinehurst" if m.group(1) == "slug" else str(uuid4())), path)


def test_no_route_answers_without_signing_in(world):  # noqa: F811
    leaks = []
    for method, path in routes():
        status = world.client.request(method, filled(world, path), json={}).status_code
        if status not in (401, 403, 422):
            leaks.append((method, path, status))
    assert leaks == []


def test_a_stranger_gets_nothing_from_this_trip_or_group(world):  # noqa: F811
    checked, leaks = 0, []
    for method, path in routes():
        if "{trip_id}" not in path and "{group_id}" not in path:
            continue
        savepoint = world.db.begin_nested()
        status = world.call(method, "outsider", filled(world, path), json={}).status_code
        if savepoint.is_active:
            savepoint.rollback()
        checked += 1
        if status < 400:
            leaks.append((method, path, status))
    assert leaks == [] and checked > 60, (checked, leaks)
