"""Itinerary, rooms, rides, private travel and targeted actions."""

from datetime import timedelta

from app.core.api import utc_now
from trip_api_fixtures import trip_api_client  # noqa: F401
from app.modules.audit.models import AuditEvent
from world import world  # noqa: F401
from test_finance import allocate, commitment, messages

ITEM = {"kind": "round", "title": "No. 2 course", "starts_at": "2027-05-01T08:00:00-04:00", "time_zone": "America/New_York"}


def item(world, **kw):
    return world.post("co", "/itinerary", ITEM | kw, 201)


def room(world, name="101", capacity=2, **kw):
    return world.post("co", "/resources", {"kind": "room", "place": "Lodge", "name": name, "room_type": "shared",
                                           "capacity": capacity} | kw, 201)["id"]


def put_in(world, resource, *names, expect=204):
    return world.call("PUT", "co", f"/api/resources/{resource}/assignments", expect,
                      json={"assignments": [{"participant_id": world.pid(n)} for n in names]})


def test_items_keep_their_own_time_zone(world):
    made = item(world)
    assert made["local_start"] == "2027-05-01T08:00" and made["starts_at"].startswith("2027-05-01T12:00")
    world.post("co", "/itinerary", ITEM | {"time_zone": "Mars/Base"}, 422)
    world.post("co", "/itinerary", ITEM | {"starts_at": "2027-05-01T08:00:00"}, 422)
    world.post("p1", "/itinerary", ITEM, 403)


def test_changes_keep_history_and_notify_only_affected_people(world):
    made = item(world, participant_ids=[world.pid("p1")])
    url = f"/api/itinerary/{made['id']}"
    body = ITEM | {"title": "No. 4 course", "participant_ids": [world.pid("p2")], "version": 1}
    assert world.call("PUT", "co", url, 200, json=body).json()["version"] == 2
    world.call("PUT", "org", url, 409, json=body)  # stale version
    for name in ("p1", "p2"):
        assert "Plan changed: No. 4 course" in messages(world, name)
    assert messages(world, "p3") == []
    history = world.get("org", url + "/history")
    assert history[1]["changes"]["title"] == {"from": "No. 2 course", "to": "No. 4 course"}
    world.get("p3", url + "/history", 403)
    assert world.get("p3", "/itinerary") == [] and len(world.get("p2", "/itinerary")) == 1
    world.post("co", url + ":cancel", {"reason": "Course closed"}, 204)
    assert "Cancelled: No. 4 course" in messages(world, "p2")


def test_guests_and_spectators_cannot_see_the_plan(world):
    for who in ("guest", "spec", "outsider"):
        for url in ("/itinerary", "/resources", "/travel/me", "/travel"):
            world.get(who, url, 403)
    world.get("spec", "/roster", 403)
    world.post("co", "/itinerary", ITEM | {"participant_ids": [world.pid("guest")]}, 422)


def test_rooms_respect_capacity_and_privacy(world):
    first, second = room(world), room(world, "102")
    put_in(world, first, "p1", "p2", "p3", expect=409)
    put_in(world, first, "p1", "p2")
    put_in(world, second, "p2", expect=409)  # one room per property
    mine = {r["name"]: r for r in world.get("p1", "/resources")}
    assert [p["name"] for p in mine["101"]["people"]] == ["P1 Golfer", "P2 Golfer"]
    assert mine["102"]["people"] is None
    assert next(r for r in world.get("p3", "/resources") if r["name"] == "101")["people"] is None
    world.call("DELETE", "co", f"/api/resources/{first}", 409)
    put_in(world, first)
    world.call("DELETE", "co", f"/api/resources/{first}", 204)


def test_travel_is_private_to_the_golfer_and_planners(world):
    body = {"arrival": {"mode": "flight", "at": "2027-04-30T15:00:00Z", "place": "RDU", "detail": "AA 100"},
            "departure": {"mode": "flight", "at": "2027-05-04T15:00:00Z", "place": "RDU"}, "room_request": "Ground floor"}
    world.call("PUT", "p1", "/travel/me", 200, json=body)
    assert world.get("p2", "/travel/me")["arrival"] is None
    world.get("p2", "/travel", 403)
    world.get("fin", "/travel", 403)
    assert next(t for t in world.get("co", "/travel") if t["name"] == "P1 Golfer")["room_request"] == "Ground floor"
    world.call("PUT", "p1", "/travel/me", 422, json=body | {"departure": body["departure"] | {"at": "2027-04-01T00:00:00Z"}})


def test_actions_disappear_when_done_and_reminders_skip_finished_people(world):
    allocate(world, commitment(world))
    decision = world.post("org", "/decisions", {"title": "Which course?", "method": "approval", "time_zone": "UTC",
                                                "deadline": (utc_now() + timedelta(days=5)).isoformat()}, 201)
    for name in ("North", "South"):
        world.post("org", "/decision-options", {"decision_id": decision["id"], "title": name, "kind": "destination", "source_name": "Resort"}, 201)
    world.post("org", f"/api/decisions/{decision['id']}:open", None, 204)
    kinds = [a["kind"] for a in world.get("p1", "/actions")]
    assert kinds.count("payment") == 2 and {"vote", "travel"} <= set(kinds) and "rsvp" not in kinds
    test_travel_is_private_to_the_golfer_and_planners(world)
    assert "travel" not in [a["kind"] for a in world.get("p1", "/actions")]
    world.post("org", "/actions:remind", {"kind": "travel", "participant_ids": [world.pid("p1")]}, 409)
    assert world.post("org", "/actions:remind", {"kind": "travel", "participant_ids": [world.pid("p2")]}) == {"sent": 1}
    group = world.get("org", "/actions/group")
    assert any(a["kind"] == "payment" for r in group for a in r["actions"])
    assert not any(a["kind"] == "payment" for r in world.get("co", "/actions/group") for a in r["actions"])
    world.get("p1", "/actions/group", 403)
    assert world.get("guest", "/actions") == []


def test_access_lists_real_permissions(world):
    assert "finance:view_all" in world.get("org", "/access")["permissions"]
    assert world.get("spec", "/access")["permissions"] == ["game:view", "score:view"]
    world.get("outsider", "/access", 403)


def test_spectators_can_find_their_leaderboard_and_learn_nothing_else(world):
    assert world.get("spec", "/api/spectating") == [{"trip_id": str(world.trip_id), "trip_name": "Pinehurst 2027"}]
    for who in ("org", "p1", "guest", "outsider"):
        assert world.get(who, "/api/spectating") == []


def test_nobody_is_asked_to_rsvp_once_answers_are_locked(world):
    world.parts["p1"].rsvp_status = "invited"
    world.db.commit()
    assert "rsvp" in [a["kind"] for a in world.get("p1", "/actions")]
    world.trip_row.status = "confirmed"
    world.db.commit()
    assert "rsvp" not in [a["kind"] for a in world.get("p1", "/actions")]


def test_deactivating_a_group_is_recorded(world):
    group = world.get("org", f"/api/trips/{world.trip_id}")["group_id"]
    world.call("DELETE", "org", f"/api/groups/{group}", 200)
    event = world.db.query(AuditEvent).filter_by(action="group.deactivated", object_id=group).one()
    assert event.actor_id == world.users["org"].id
