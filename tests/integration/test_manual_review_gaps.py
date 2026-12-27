"""Gaps found in manual end-to-end testing: trip setup, roster, history and decision presentation."""

from datetime import date, timedelta

import pytest

from app.modules.trips.models import TripParticipant
from test_decisions import decision, option, soon, vote  # noqa: F401
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401


def test_trip_setup_keeps_proposals_apart_from_costs_and_from_guests(world):  # noqa: F811
    group = world.get("org", "")["group_id"]
    start = date.today() + timedelta(days=90)
    body = {"group_id": group, "name": "Scottsdale", "start_date": str(start), "end_date": str(start + timedelta(days=2)),
            "budget_per_person": "1800.50", "trip_character": "Social and recreational",
            "proposed_origins": "Hyderabad, Mumbai", "my_origin": "Bangalore"}
    created = world.post("org", "/api/trips", body, 201)
    assert "budget_per_person" not in created  # trip details also reach guests
    path = f"/api/trips/{created['id']}"
    seen = world.get("org", f"{path}/assumptions")
    assert (seen["budget_per_person"], seen["proposed_origins"], seen["my_origin"]) == ("1800.50", "Hyderabad, Mumbai", "Bangalore")
    assert seen["states"] == {"destination": "undecided", "dates": "proposed", "budget": "proposed",
                              "character": "proposed", "origins": "proposed"}
    assert world.get("org", f"{path}/finance/me")["obligations"] == []
    for bad in ("-1", "10.999", "abc"):
        world.post("org", "/api/trips", {**body, "budget_per_person": bad}, 422)


def test_undecided_assumptions_and_older_callers_keep_working(world):  # noqa: F811
    world.call("PUT", "org", "/assumptions", 200, json={"proposed_origins": "Pune"})
    world.call("PUT", "org", "/assumptions", 200, json={"budget_per_person": "0"})
    seen = world.get("org", "/assumptions")
    assert seen["proposed_origins"] == "Pune" and seen["states"]["budget"] == "proposed"
    assert "Budget per golfer" not in seen["missing"] and seen["states"]["character"] == "undecided"


def test_opening_the_trip_marks_an_invitation_as_viewed(world):  # noqa: F811
    part = world.db.get(TripParticipant, world.parts["p1"].id)
    part.rsvp_status = "invited"
    world.db.commit()
    assert world.get("p1", "/access")["rsvp_status"] == "viewed"
    assert world.get("p1", "/access")["rsvp_status"] == "viewed"
    history = world.get("p1", "/rsvp/history")
    assert [h["new_status"] for h in history].count("viewed") == 1
    assert world.get("p2", "/access")["rsvp_status"] == "confirmed"


def test_history_names_who_changed_and_keeps_removed_people(world):  # noqa: F811
    world.call("PATCH", "org", f"/participants/{world.pid('p1')}/role", 200, json={"role": "captain", "reason": "Team A lead"})
    world.call("DELETE", "org", f"/participants/{world.pid('p1')}", 200)
    log = world.get("org", "/audit")
    changed = next(e for e in log["events"] if e["action"] == "participant.role_changed")
    assert changed["subject"] == "P1 Golfer" and changed["change"] == {"from": "player", "to": "captain"}
    assert log["verified"] and next(e for e in log["events"] if e["action"] == "participant.removed")["subject"] == "P1 Golfer"
    world.get("p2", "/audit", 403)


@pytest.mark.parametrize("who", ["p1", "cap", "guest", "spec"])
def test_only_the_organizer_changes_roles_or_sends_reminders(world, who):  # noqa: F811
    world.call("PATCH", who, f"/participants/{world.pid('p2')}/role", 403, json={"role": "organizer"})
    world.call("POST", who, "/actions:remind", 403, json={"kind": "travel", "participant_ids": [world.pid("p2")]})


def test_room_reminders_are_accepted_and_skip_people_with_nothing_to_do(world):  # noqa: F811
    world.call("POST", "org", "/actions:remind", 409, json={"kind": "room", "participant_ids": [world.pid("p2")]})


def test_late_options_and_conflicting_golf_rounds_are_pointed_out(world, decision):  # noqa: F811
    did, _ = decision(start=False)
    option(world, did, "Palm Springs", golf_rounds=2, inclusions="3 golf rounds, two nights")
    option(world, did, "Agreeing", golf_rounds=3, inclusions="Three rounds and breakfast")
    world.post("org", f"/api/decisions/{did}:open")
    option(world, did, "Orlando", late_action="extend", new_deadline=soon(days=6))
    options = {o["title"]: o for o in world.get("p1", f"/api/decisions/{did}")["options"]}
    assert "3 golf rounds" in options["Palm Springs"]["warnings"][0] and options["Palm Springs"]["golf_rounds"] == 2
    assert options["Agreeing"]["warnings"] == []
    assert options["Orlando"]["added_late"] and not options["Palm Springs"]["added_late"]


def test_updating_a_vote_never_raises_participation(world, decision):  # noqa: F811
    did, (pine, bandon) = decision()
    for expected in (1, 2):
        assert vote(world, "p1", did, {pine: 1, bandon: 2})["revision"] == expected
        assert world.get("org", f"/api/decisions/{did}")["participation"]["responded"] == 1
    assert world.get("p2", f"/api/decisions/{did}")["my_response"] is None


def test_voting_cannot_open_with_fewer_than_two_options(world, decision):  # noqa: F811
    for method in ("ranked", "approval", "single", "score", "availability"):
        did, _ = decision(method=method, titles=("Only one",), start=False)
        world.post("org", f"/api/decisions/{did}:open", None, 409)
        option(world, did, "Second")
        assert world.get("p1", f"/api/decisions/{did}")["status"] == "draft"  # adding never opens it
        world.post("org", f"/api/decisions/{did}:open")
