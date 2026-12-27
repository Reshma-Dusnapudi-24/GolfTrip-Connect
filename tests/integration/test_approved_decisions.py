"""The five product decisions approved for the PoC, and regression tests for the remaining audit findings."""

import csv
import io
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.core import observability
from app.modules.audit.models import AuditEvent
from app.modules.decisions import service as decisions
from app.modules.decisions.models import DecisionOption, OptionSuggestion
from app.modules.decisions.schemas import LateAction
from app.modules.notifications.models import OutboxEvent
from app.modules.trips.models import TripParticipant
from test_decisions import decision, option, soon, vote  # noqa: F401
from test_finance import allocate, commitment, day, decide, mine, pay
from test_golf import golf  # noqa: F401
from test_memories import upload
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401

IDEA = {"title": "Streamsong", "kind": "destination", "source_name": "Friend's quote", "price_amount": "1200.00",
        "price_basis": "per_person"}


def seen(world, did, who):  # noqa: F811
    return world.get(who, f"/api/decisions/{did}")


def audits(world, action):  # noqa: F811
    return world.db.scalars(select(AuditEvent).where(AuditEvent.action == action)).all()


# ---------------------------------------------------------------- 1. suggestions during voting

def test_a_suggestion_joins_the_ballot_only_when_an_organizer_approves_it(world, decision):  # noqa: F811
    did, (a, b) = decision("single")
    vote(world, "p2", did, {a: True})
    sid = world.post("p1", f"/api/decisions/{did}/suggestions", IDEA, 201)["id"]
    assert len(seen(world, did, "org")["options"]) == 2  # not on the ballot
    assert [s["title"] for s in seen(world, did, "p1")["suggestions"]] == ["Streamsong"]
    assert seen(world, did, "p3")["suggestions"] == []  # other golfers do not see it while it waits
    assert seen(world, did, "org")["suggestions"][0]["by"] == "P1 Golfer"

    url = f"/api/option-suggestions/{sid}"
    for who in ("p1", "p2", "guest", "outsider"):
        world.post(who, f"{url}:approve", {"late_action": "reopen", "new_deadline": soon(days=5)}, 403)
    world.post("org", f"{url}:approve", {}, 409)  # voting is under way: say what happens to votes
    assert seen(world, did, "org")["suggestions"][0]["status"] == "pending"

    world.post("org", f"{url}:approve", {"late_action": "reopen", "new_deadline": soon(days=5)}, 201)
    after = seen(world, did, "org")
    added = next(o for o in after["options"] if o["title"] == "Streamsong")
    assert added["added_by"] == "P1 Golfer" and after["suggestions"][0]["status"] == "approved"
    assert seen(world, did, "p2")["my_response"]["needs_review"] is True
    world.post("org", f"{url}:approve", {"late_action": "reopen", "new_deadline": soon(days=6)}, 409)  # once only
    assert audits(world, "decision.suggestion_approved")


def test_suggestions_are_refused_when_they_should_be(world, decision):  # noqa: F811
    draft, _ = decision("single", start=False)
    world.post("p1", f"/api/decisions/{draft}/suggestions", IDEA, 409)  # not voting yet
    did, _ = decision("single")
    url = f"/api/decisions/{did}/suggestions"
    for who in ("guest", "spec", "outsider"):
        world.post(who, url, IDEA, 403)
    world.post("p1", url, IDEA | {"title": "bandon"}, 409)  # already an option
    sid = world.post("p1", url, IDEA, 201)["id"]
    world.post("p2", url, IDEA, 409)  # already suggested
    world.post("p1", url, IDEA | {"title": "..."}, 422)
    world.post("org", f"/api/option-suggestions/{sid}:decline", {"reason": "Too far for a weekend"}, 204)
    mine_ = seen(world, did, "p1")["suggestions"][0]
    assert (mine_["status"], mine_["reason"]) == ("declined", "Too far for a weekend")
    world.call("PATCH", "p3", "/rsvp", 200, json={"status": "declined"})
    world.post("p3", url, IDEA | {"title": "Sand Valley"}, 403)


@pytest.mark.parametrize("route", ["option", "golftrip package", "revise"])
def test_golfers_cannot_put_an_option_on_a_vote_under_way_by_any_route(world, decision, route):  # noqa: F811
    did, (a, _) = decision("single")
    before = world.db.scalar(select(func.count()).select_from(DecisionOption))
    for state in ("open", "closed"):
        if state == "closed":
            world.post("org", f"/api/decisions/{did}:close")
        for late in ({}, {"late_action": "justify", "justification": "I really want this"},
                     {"late_action": "extend", "new_deadline": soon(days=9)}, {"late_action": "reopen", "new_deadline": soon(days=9)}):
            for who in ("p1", "cap", "fin", "guest"):
                if route == "option":
                    response = world.call("POST", who, "/decision-options", json=IDEA | {"decision_id": did} | late)
                elif route == "golftrip package":
                    response = world.call("POST", who, "/golftrip-offers/mock-desert:add", json={"decision_id": did} | late)
                else:
                    response = world.call("POST", who, f"/api/decisions/{did}/options/{a}:revise", json=IDEA | late)
                assert response.status_code in (403, 409), (state, who, late, response.text)
    assert world.db.scalar(select(func.count()).select_from(DecisionOption)) == before
    assert seen(world, did, "org")["options_version"] == 2


@pytest.mark.parametrize("breaks_at", ["decision.option_added", "decision.suggestion_approved", "notice"])
def test_an_approval_that_fails_part_way_leaves_nothing_behind(world, decision, monkeypatch, breaks_at):  # noqa: F811
    did, _ = decision("single")
    sid = world.post("p1", f"/api/decisions/{did}/suggestions", IDEA, 201)["id"]

    def counts():
        # This trip's rows only: other test groups commit to the same database while this runs.
        mine = (select(func.count()).select_from(DecisionOption).where(DecisionOption.decision_id == did),
                select(func.count()).select_from(AuditEvent).where(AuditEvent.scope == f"trip:{world.trip_id}"),
                select(func.count()).select_from(OutboxEvent).where(OutboxEvent.payload["trip_id"].astext == str(world.trip_id)))
        return [world.db.scalar(q) for q in mine]

    before = counts()
    real_record, real_notify = decisions.audit.record, decisions.notify

    def record(db, actor, action, *args, **kwargs):
        if action == breaks_at:
            raise RuntimeError("storage failed")
        return real_record(db, actor, action, *args, **kwargs)

    def notify(db, users, kind, title, *args, **kwargs):
        if breaks_at == "notice" and title.startswith("Your suggestion was"):
            raise RuntimeError("storage failed")
        return real_notify(db, users, kind, title, *args, **kwargs)

    monkeypatch.setattr(decisions.audit, "record", record)
    monkeypatch.setattr(decisions, "notify", notify)
    with pytest.raises(RuntimeError):
        decisions.approve_suggestion(world.db, sid, LateAction(late_action="reopen", new_deadline=soon(days=5)), world.users["org"].id)
    assert counts() == before
    row = world.db.get(OptionSuggestion, sid)
    world.db.refresh(row)
    assert (row.status, row.option_id, row.decided_by) == ("pending", None, None)
    assert seen(world, did, "org")["options_version"] == 2

    monkeypatch.undo()
    decisions.approve_suggestion(world.db, sid, LateAction(late_action="reopen", new_deadline=soon(days=5)), world.users["org"].id)
    assert [a - b for a, b in zip(counts(), before)][0] == 1 and counts()[2] > before[2]


# ---------------------------------------------------------------- 2. moving a deposit credit

def with_credit(world):  # noqa: F811
    """P1 paid a 50.00 deposit, then 20.00 of that deposit was waived."""
    allocate(world, commitment(world))
    deposit, balance = mine(world, "p1")["obligations"]
    decide(world, "org", pay(world, "p1", deposit, "50.00"))
    world.post("org", f"/api/obligations/{deposit['id']}/adjustments", {"kind": "waiver", "amount": "20.00", "reason": "Organizer gesture"}, 204)
    return mine(world, "p1")["obligations"]


def move(world, source, target, amount, who="org", expect=204, **kw):  # noqa: F811
    return world.post(who, f"/api/obligations/{source['id']}/credit-transfers", {
        "target_obligation_id": target["id"], "amount": amount, "reason": "Agreed with P1"} | kw, expect)


def test_credit_moves_only_on_approval_and_every_cent_is_kept(world):  # noqa: F811
    deposit, balance = with_credit(world)
    assert (deposit["credit"], balance["balance"]) == ("20.00", "150.00")  # nothing moved by itself
    owed = float(mine(world, "p1")["totals"]["balance"])
    for who in ("p1", "p2", "cap"):
        move(world, deposit, balance, "20.00", who=who, expect=403)
    move(world, deposit, balance, "20.01", expect=422)
    move(world, deposit, deposit, "1.00", expect=422)
    other = mine(world, "p2")["obligations"][1]
    move(world, deposit, other, "1.00", expect=422)  # another golfer's share

    request = str(uuid4())
    move(world, deposit, balance, "20.00", who="fin", request_id=request)
    move(world, deposit, balance, "20.00", who="fin", request_id=request)  # a retried send
    deposit, balance = mine(world, "p1")["obligations"]
    assert (deposit["balance"], deposit["status"], balance["balance"]) == ("0.00", "paid", "130.00")
    assert float(mine(world, "p1")["totals"]["balance"]) == owed
    assert len(audits(world, "obligation.credit_transferred")) == 1
    move(world, deposit, balance, "0.01", expect=422)  # nothing left


def test_a_credit_transfer_leaves_the_books_reconciled(world):  # noqa: F811
    deposit, balance = with_credit(world)

    def books():
        figures = world.post("org", ":reconcile-financials", {"close": False}, 200)
        totals = world.get("org", "/finance")["totals"]
        # Signed: money owed to the trip less money owed back to golfers.
        net = sum(float(i["amount"]) for i in figures["items"])
        unchanged = [figures[k] for k in ("cost", "obligations", "payments_confirmed", "refunds", "vendor_payments")]
        return unchanged, [totals[k] for k in ("owed", "paid", "pending", "balance")], net, float(figures["variance"])

    before = books()
    for who in ("co", "cap", "p1", "p2", "guest", "spec", "outsider"):
        move(world, deposit, balance, "20.00", who=who, expect=403)
    assert books() == before
    move(world, deposit, balance, "20.00")
    after = books()
    assert after[:3] == before[:3]  # the same money, only applied to a different item
    # The difference counts a credit and a debt separately, so netting 20.00 lowers it by exactly 40.00.
    assert before[3] - after[3] == 40.0
    move(world, deposit, balance, "20.00", expect=422)  # without an id a second try still finds no credit
    assert books() == after
    assert world.post("org", ":reconcile-financials", {"close": False}, 200)["adjustments"]["credit_transfer"] in ("0.00", 0)


def test_credit_cannot_move_to_money_owed_to_someone_else(world):  # noqa: F811
    deposit, _ = with_credit(world)
    other = commitment(world, vendor="Cart Hire", description="Carts", category="transport", amount="240.00", deposit_amount="0",
                       deposit_due=None, recipient_user_id=str(world.users["fin"].id))
    allocate(world, other)
    carts = next(o for o in mine(world, "p1")["obligations"] if o["description"] == "Carts")
    move(world, deposit, carts, "5.00", expect=422)


# ---------------------------------------------------------------- 3. due dates

def test_a_booked_cost_needs_the_date_it_is_due(world):  # noqa: F811
    base = {"vendor": "Pine Lodge", "description": "Lodge", "category": "lodging", "amount": "900.00",
            "recipient_user_id": str(world.users["org"].id)}
    refused = world.post("org", "/cost-commitments", base, 422)
    assert "date the balance is due" in str(refused)
    world.post("org", "/cost-commitments", base | {"description": "All up front", "deposit_amount": "900.00", "deposit_due": day(3)}, 201)
    estimate = world.post("org", "/cost-commitments", base | {"status": "estimated"}, 201)["id"]
    world.post("org", f"/api/commitments/{estimate}:confirm", None, 409)
    url = f"/api/commitments/{estimate}/due-dates"
    for who in ("p1", "co", "outsider"):
        world.call("PUT", who, url, 403, json={"balance_due": day(20), "reason": "Vendor confirmed"})
    world.call("PUT", "org", url, 422, json={"reason": "Nothing given"})
    world.call("PUT", "org", url, 422, json={"deposit_due": day(20), "balance_due": day(10), "reason": "Wrong order"})
    world.call("PUT", "org", url, 204, json={"balance_due": day(20), "reason": "Vendor confirmed"})
    world.post("org", f"/api/commitments/{estimate}:confirm", None, 204)
    assert audits(world, "commitment.due_dates_set")


# ---------------------------------------------------------------- 4. removing a group member

def group_url(world, who):  # noqa: F811
    return f"/api/groups/{world.group.id}/members/{world.users[who].id}"


def seat(world, who):  # noqa: F811
    row = world.db.get(TripParticipant, world.parts[who].id)
    world.db.refresh(row)
    return row


def test_removal_reviews_trip_access_and_keeps_money_and_history(world):  # noqa: F811
    allocate(world, commitment(world))
    for who in ("p1", "co"):
        world.call("GET", who, f"{group_url(world, 'p2')}/trip-access", 403)
    review = world.get("org", f"{group_url(world, 'p2')}/trip-access")
    assert [(t["trip_name"], t["role"], t["owes_money"], t["only_organizer"]) for t in review] == [("Pinehurst 2027", "player", True, False)]
    owed_before = world.get("org", "/finance")["totals"]["owed"]

    world.call("DELETE", "org", f"{group_url(world, 'p2')}?revoke_trip={world.trip_id}", 200)
    assert seat(world, "p2").is_active is False
    world.get("p2", "/finance/me", 403)
    assert world.get("org", "/finance")["totals"]["owed"] == owed_before
    assert any(e.reason == "Removed from the group" for e in audits(world, "participant.removed"))


def test_access_is_ended_only_for_the_trips_chosen_and_never_orphans_a_trip(world):  # noqa: F811
    world.call("DELETE", "org", group_url(world, "p3"), 200)  # no trip chosen
    assert seat(world, "p3").is_active is True
    world.call("DELETE", "org", f"{group_url(world, 'p4')}?revoke_trip={uuid4()}", 409)
    world.call("PATCH", "org", f"/participants/{world.pid('org')}/role", 409, json={"role": "player"})
    world.call("PATCH", "org", f"/participants/{world.pid('co')}/role", 200, json={"role": "organizer"})
    world.call("PATCH", "co", f"/participants/{world.pid('org')}/role", 200, json={"role": "player"})
    review = world.get("org", f"{group_url(world, 'co')}/trip-access")
    assert review[0]["only_organizer"] is True and review[0]["owes_money"] is None  # no longer allowed to see money
    world.call("DELETE", "org", f"{group_url(world, 'co')}?revoke_trip={world.trip_id}", 409)
    assert seat(world, "co").is_active is True
    assert any(m["user_id"] == str(world.users["co"].id) for m in world.get("org", f"/api/groups/{world.group.id}/members")["items"])


# ---------------------------------------------------------------- 5. photos after closure

def test_a_photo_can_still_be_deleted_for_privacy_after_the_trip_closes(world):  # noqa: F811
    media = upload(world, "p1")["id"]
    world.trip_row.status = "closed"
    world.db.commit()
    world.call("DELETE", "p2", f"/api/media/{media}", 403)
    world.call("DELETE", "p1", f"/api/media/{media}", 204)
    world.call("GET", "org", f"/api/media/{media}", 403)
    assert audits(world, "media.deleted")


# ---------------------------------------------------------------- remaining audit findings

def test_ballots_with_no_yes_are_not_reported_as_no_votes(world, decision):  # noqa: F811
    did, (a, b) = decision("availability")
    vote(world, "p1", did, {a: "no", b: "no"})
    world.post("org", f"/api/decisions/{did}:close")
    assert seen(world, did, "org")["results"]["outcome"] == "no_support"


def test_group_prices_need_a_known_headcount_and_sample_offers_need_dollars(world, decision):  # noqa: F811
    did, _ = decision("single", start=False)
    world.db.query(TripParticipant).filter(TripParticipant.trip_id == world.trip_id).update({"rsvp_status": "interested"})
    world.db.commit()
    option(world, did, "House", price_amount="2400.00", price_basis="group")
    house = seen(world, did, "org")["options"][-1]
    assert house["per_person"] is None and "not known" in house["per_person_note"]
    world.trip_row.currency = "EUR"
    world.db.commit()
    world.post("org", "/golftrip-offers/mock-desert:add", {"decision_id": did}, 409)


def test_the_export_lists_funding_that_is_not_a_golfers_share(world):  # noqa: F811
    cid = commitment(world)
    world.post("org", f"/api/commitments/{cid}/entries", {"kind": "sponsorship", "amount": "100.00", "reason": "Club sponsor"}, 204)
    rows = list(csv.reader(io.StringIO(world.call("GET", "org", "/finance/export", 200).text)))
    assert ["sponsorship", "100.00"] in rows


def test_alerts_from_any_process_are_counted_together(monkeypatch, tmp_path):
    monkeypatch.setenv("ALERT_LOG", str(tmp_path / "alerts.jsonl"))
    observability.alert("sync_backlog", pending=600)
    observability.alert("sync_backlog", pending=700)
    assert observability.recorded_alerts() == {"sync_backlog": 2}
    assert "700" not in (tmp_path / "alerts.jsonl").read_text(encoding="utf-8")


def test_a_handicap_corrected_before_the_start_is_used(world, golf):  # noqa: F811
    rid = golf(start=False)
    world.post("p1", "/handicaps", {"index": "9.0", "source": "New club card", "method": "self_reported", "effective_date": "2026-02-01"}, 201)
    world.post("org", f"/api/rounds/{rid}:start", None, 204)
    player = next(p for p in world.get("p1", f"/api/rounds/{rid}")["players"] if p["id"] == world.pid("p1"))
    assert float(player["handicap_index"]) == 9.0
