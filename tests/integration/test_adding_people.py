"""Adding group members to a trip: one or many, without duplicates, and what follows from it."""

from uuid import uuid4

from sqlalchemy import select

from app.database.models import GroupMembership, TripParticipant, User
from app.modules.notifications.models import OutboxEvent
from test_decisions import decision, vote  # noqa: F401
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401


def member(world, key, active=True):  # noqa: F811
    """A group member who is not on the trip yet."""
    user = User(email=f"{key}-{uuid4().hex}@example.com", password_hash="x", first_name=key.title(), last_name="Golfer",
                time_zone="UTC", is_active=True, is_email_verified=True)
    world.db.add(user)
    world.db.flush()
    world.db.add(GroupMembership(group_id=world.group.id, user_id=user.id, role="player", is_active=active))
    world.db.commit()
    world.users[key] = user
    return str(user.id)


def add(world, ids, who="org", expect=200):  # noqa: F811
    response = world.call("POST", who, "/participants:bulk", expect, json={"user_ids": ids})
    return response.json()


def notices(world, user_id, kind):  # noqa: F811
    return [e for e in world.db.scalars(select(OutboxEvent.payload)) if e.get("kind") == kind and e["user_id"] == user_id]


def roster(world, who="org"):  # noqa: F811
    return {r["user_id"]: r for r in world.get(who, "/roster")}


def test_several_members_are_invited_once_and_take_no_place(world):  # noqa: F811
    ann, ben = member(world, "ann"), member(world, "ben")
    confirmed = sum(1 for r in roster(world).values() if r["rsvp_status"] == "confirmed" and r["role"] != "spectator")

    result = add(world, [ann, ben, ann])
    assert result == {"added": [ann, ben], "restored": [], "already_on_trip": []}
    people = roster(world)
    assert {people[ann]["rsvp_status"], people[ben]["rsvp_status"]} == {"invited"}
    assert people[ann]["role"] == "player" and people[ann]["email"].startswith("ann-")
    assert sum(1 for r in people.values() if r["rsvp_status"] == "confirmed" and r["role"] != "spectator") == confirmed
    assert len(notices(world, ann, "trip_invited")) == 1

    again = add(world, [ann, ben])
    assert again == {"added": [], "restored": [], "already_on_trip": [ann, ben]}
    world.post("org", "/participants", {"user_id": ann, "role": "player"}, 409)
    rows = world.db.scalars(select(TripParticipant).where(TripParticipant.trip_id == world.trip_id)).all()
    assert len(rows) == len({r.user_id for r in rows})
    assert len(notices(world, ann, "trip_invited")) == 1


def test_bulk_add_is_all_or_nothing_and_limited_to_the_group(world):  # noqa: F811
    ann = member(world, "ann")
    gone = member(world, "gone", active=False)
    for stranger in (str(world.users["outsider"].id), gone, str(uuid4())):
        add(world, [ann, stranger], expect=409)
        assert ann not in roster(world)
    add(world, [], expect=422)


def test_only_roster_managers_add_and_only_they_see_addresses(world):  # noqa: F811
    ann = member(world, "ann")
    for who in ("fin", "cap", "p1", "guest", "spec", "outsider"):
        add(world, [ann], who=who, expect=403)
    assert add(world, [ann], who="co")["added"] == [ann]
    assert all("email" in r for r in roster(world, "co").values())
    for who in ("fin", "p1", "guest"):
        mine = str(world.users[who].id)
        assert [uid for uid, r in roster(world, who).items() if "email" in r] == [mine]


def test_removed_people_come_back_as_invited(world):  # noqa: F811
    world.call("DELETE", "org", f"/participants/{world.pid('p1')}", 200)
    p1 = str(world.users["p1"].id)
    assert add(world, [p1], who="co")["restored"] == [p1]
    assert roster(world)[p1]["rsvp_status"] == "invited"

    world.call("DELETE", "org", f"/participants/{world.pid('co')}", 200)
    world.call("PATCH", "org", f"/participants/{world.pid('cap')}/role", 200, json={"role": "co_organizer"})
    add(world, [str(world.users["co"].id)], who="cap", expect=403)  # a co-organizer cannot bring back an equal


def test_replies_drive_the_places_and_a_full_trip_waitlists(world):  # noqa: F811
    ann, ben = member(world, "ann"), member(world, "ben")
    add(world, [ann, ben])
    places = world.get("org", "/rsvp/summary")["confirmed_capacity_count"]
    world.call("PATCH", "org", "", 200, json={"capacity": places + 1})
    for status, taken in (("interested", places), ("declined", places), ("confirmed", places + 1)):
        world.call("PATCH", "ann", "/rsvp", 200, json={"status": status})
        summary = world.get("org", "/rsvp/summary")
        assert (summary["confirmed_capacity_count"], summary["available_capacity"]) == (taken, places + 1 - taken)
    assert world.call("PATCH", "ben", "/rsvp", 200, json={"status": "confirmed"}).json()["rsvp_status"] == "waitlisted"
    assert world.get("org", "/rsvp/summary")["available_capacity"] == 0


def test_someone_added_after_voting_opened_is_told_counted_and_can_vote(world, decision):  # noqa: F811
    did, (first, second) = decision()
    eligible = world.get("org", f"/api/decisions/{did}")["participation"]["eligible"]

    ann = member(world, "ann")
    add(world, [ann])
    assert len(notices(world, ann, "decision_open")) == 1
    assert world.get("org", f"/api/decisions/{did}")["participation"]["eligible"] == eligible + 1
    assert world.get("ann", f"/api/decisions/{did}")["can"]["vote"]
    vote(world, "ann", did, {first: 1, second: 2})
    assert world.get("org", f"/api/decisions/{did}")["participation"]["responded"] == 1
    assert add(world, [ann])["already_on_trip"] == [ann] and len(notices(world, ann, "decision_open")) == 1
