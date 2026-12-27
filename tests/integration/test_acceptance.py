"""Acceptance evidence that no other test asserted directly."""

from sqlalchemy import select

from app.modules.finance.models import ObligationExemption, ObligationTransition
from test_decisions import decision, option  # noqa: F401
from test_finance import allocate, commitment, decide, mine, pay
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401


def test_an_option_says_who_added_it_when_what_is_unknown_and_how_fresh_it_is(world, decision):  # noqa: F811
    did, _ = decision("single", start=False)
    option(world, did, "Sand Valley", who="p1", source_checked_at="2026-01-10T12:00:00Z")
    added = world.get("p2", f"/api/decisions/{did}")["options"][-1]
    assert added["added_by"] == "P1 Golfer" and added["added_at"]
    assert {"dates", "travel time", "golf included", "lodging"} <= set(added["unknowns"])
    assert added["source_checked_at"].startswith("2026-01-10") and added["checked_days_ago"] > 300


def test_an_exemption_carries_its_reason_and_approver(world):  # noqa: F811
    world.post("org", "/obligation-exemptions", {"participant_id": world.pid("cap"), "reason": "Coaching the group"}, 204)
    row = world.db.scalar(select(ObligationExemption).where(ObligationExemption.participant_id == world.parts["cap"].id))
    assert (row.reason, row.approved_by) == ("Coaching the group", world.users["org"].id) and row.created_at
    assert world.get("cap", "/finance/me")["exemption"] == "Coaching the group"


def test_every_money_status_change_records_who_when_why_and_the_evidence(world):  # noqa: F811
    allocate(world, commitment(world))
    owed = mine(world, "p1")["obligations"][0]
    decide(world, "org", pay(world, "p1", owed, "50.00", reference="Transfer 884"))
    history = world.get("p1", f"/api/obligations/{owed['id']}/history")["transitions"]
    assert [t["to"] for t in history][-1] == "paid"
    assert all(t["by"] and t["at"] and t["reason"] for t in history)
    assert history[-1]["evidence"] and history[-1]["by"] == "Org Golfer"
    rows = world.db.scalars(select(ObligationTransition).where(ObligationTransition.obligation_id == owed["id"])).all()
    assert len(rows) == len(history)


def test_statements_and_exports_carry_time_status_and_references_but_no_credentials(world):  # noqa: F811
    allocate(world, commitment(world))
    owed = mine(world, "p1")["obligations"][0]
    paid = pay(world, "p1", owed, "10.00", reference="Transfer 12", evidence="Screenshot kept by me")
    for who, url in (("org", "/finance/export"), ("p1", "/finance/me/statement")):
        text = world.call("GET", who, url, 200).text
        assert "Generated," in text and "Status" in text and owed["id"] in text and paid["id"] in text
        assert "does not hold" in text and "Screenshot kept by me" not in text
