"""Room numbers, beds, capacity and correcting a saved room. The number format is a PoC rule."""

import pytest
from sqlalchemy import func, select

from app.modules.audit.models import AuditEvent
from app.modules.planning.models import TripResource
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401


def body(**kw):
    return {"kind": "room", "place": "Desert Lodge", "name": "101", "room_type": "shared", "capacity": 2} | kw


def saved(world):  # noqa: F811
    return world.db.scalar(select(func.count()).select_from(TripResource).where(TripResource.trip_id == world.trip_id))


def refused(world, field, expect=422, **kw):  # noqa: F811
    before = saved(world)
    response = world.call("POST", "co", "/resources", expect, json=body(**kw))
    assert saved(world) == before
    if expect == 422:
        assert field in [e["field"] for e in response.json()["errors"]], response.text
    return response


@pytest.mark.parametrize("number", ["101", "102", "107", "A101", "101A", "A-101", "  B-12  ", "7"])
def test_room_numbers_are_accepted(world, number):  # noqa: F811
    world.post("co", "/resources", body(name=number), 201)


@pytest.mark.parametrize("number", ["nvc nknkv mv", "idjc", "abc", "Lake suite", "", "   ", "10 1", "101!", "#101", "A--101",
                                    "-101", "101-", "1_01", "101/2", "1" * 21])
def test_anything_else_is_refused_and_nothing_is_saved(world, number):  # noqa: F811
    refused(world, "name", name=number)


@pytest.mark.parametrize("capacity", [0, -1, 1.5, "two", None, "", 61])
def test_capacity_is_a_positive_whole_number(world, capacity):  # noqa: F811
    refused(world, "capacity", capacity=capacity)


def test_a_private_room_may_sleep_more_than_one(world):  # noqa: F811
    world.post("co", "/resources", body(room_type="private", capacity=2), 201)


@pytest.mark.parametrize("beds", ["1 king", "2 queens", "2 twins", "Bunk beds", "1 king + sofa bed", "Three singles", None, ""])
def test_real_bed_configurations_are_accepted(world, beds):  # noqa: F811
    world.post("co", "/resources", body(beds=beds), 201)


@pytest.mark.parametrize("beds", ["ncmm", "asdf ghjk", "12345"])
def test_meaningless_beds_are_refused(world, beds):  # noqa: F811
    refused(world, "beds", beds=beds)


def test_a_number_is_used_once_per_property_whatever_the_case(world):  # noqa: F811
    world.post("co", "/resources", body(name="A101"), 201)
    refused(world, "name", expect=409, name="a101", place=" desert lodge ")
    world.post("co", "/resources", body(name="a101", place="Other Lodge"), 201)


def test_an_old_room_is_flagged_and_can_be_corrected_without_losing_anyone(world):  # noqa: F811
    old = TripResource(trip_id=world.trip_id, kind="room", place="Desert Lodge", name="nvc nknkv mv", room_type="shared", capacity=2)
    world.db.add(old)
    world.db.commit()
    url = f"/api/resources/{old.id}"
    world.call("PUT", "co", f"{url}/assignments", 204, json={"assignments": [{"participant_id": world.pid(p)} for p in ("p1", "p2")]})

    seen = {who: world.get(who, "/resources")[0] for who in ("co", "p1")}
    assert seen["co"]["needs_correction"] is True and seen["p1"]["needs_correction"] is False

    world.call("PUT", "p1", url, 403, json=body())
    world.call("PUT", "co", url, 422, json=body(name="still wrong"))
    world.call("PUT", "co", url, 409, json=body(capacity=1))  # two people are in it
    world.call("PUT", "co", url, 422, json=body(kind="ride", room_type=None))
    world.call("PUT", "co", url, 204, json=body(name="A-101", beds="2 queens"))
    after = world.get("co", "/resources")[0]
    assert (after["name"], after["needs_correction"], after["occupied"]) == ("A-101", False, 2)
    change = world.db.scalars(select(AuditEvent).where(AuditEvent.action == "room.updated")).one()
    assert change.data["name"] == {"from": "nvc nknkv mv", "to": "A-101"}


def test_correcting_cannot_take_another_rooms_number(world):  # noqa: F811
    world.post("co", "/resources", body(name="101"), 201)
    second = world.post("co", "/resources", body(name="102"), 201)["id"]
    world.call("PUT", "co", f"/api/resources/{second}", 409, json=body(name="101"))
