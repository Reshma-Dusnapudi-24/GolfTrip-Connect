"""Failures found by an independent audit, each reproduced before it was fixed."""

from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

import pytest

from app.modules.audit.models import AuditEvent
from app.modules.finance.service import daily_status_check
from test_decisions import decision, option, soon, vote  # noqa: F401
from test_finance import allocate, commitment, day, decide, mine, pay
from test_golf import CARD, FOUR, STROKE, event, golf, players, statuses, sync  # noqa: F401
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401


def seen(world, did, who="org"):  # noqa: F811
    return world.get(who, f"/api/decisions/{did}")


# ---------------------------------------------------------------- decide

def test_votes_of_removed_or_declined_golfers_are_not_counted(world, decision):  # noqa: F811
    did, (a, b) = decision("single")
    vote(world, "p1", did, {a: True}, reasons=[{"code": "price", "option_id": a}])
    vote(world, "p2", did, {a: True})
    vote(world, "p3", did, {b: True})
    world.call("DELETE", "org", f"/participants/{world.pid('p1')}", 200)
    world.call("PATCH", "p2", "/rsvp", 200, json={"status": "declined"})
    world.post("org", f"/api/decisions/{did}:close")
    after = seen(world, did)
    assert sum(row["value"] for row in after["results"]["rows"]) == 1 and after["results"]["leaders"] == [b]
    assert after["participation"]["responded"] == 1 and after["reasons"] == []


def test_only_the_organizer_can_reopen_a_closed_vote_by_any_route(world, decision):  # noqa: F811
    did, _ = decision("single")
    world.post("org", f"/api/decisions/{did}:close")
    option(world, did, "Late", who="co", expect=403, late_action="reopen", new_deadline=soon(days=5))
    assert seen(world, did)["status"] == "closed"
    option(world, did, "Late", who="org", late_action="reopen", new_deadline=soon(days=5))


def test_choosing_one_of_tied_leaders_is_not_an_override(world, decision):  # noqa: F811
    did, (a, b) = decision("single")
    vote(world, "p1", did, {a: True})
    vote(world, "p2", did, {b: True})
    world.post("org", f"/api/decisions/{did}:close")
    record = world.post("org", f"/api/decisions/{did}:finalize", {
        "outcome_option_id": a, "rationale": "Tie broken for the shorter flight", "low_participation_reason": "Holiday week"})
    assert record["overrode_result"] is False


def test_the_record_keeps_every_reason_not_only_the_top_three(world, decision):  # noqa: F811
    did, (a, b) = decision("single")
    codes = ["price", "dates", "lodging", "room", "dining"]
    vote(world, "p1", did, {a: True}, reasons=[{"code": c, "option_id": a} for c in codes])
    world.post("org", f"/api/decisions/{did}:close")
    record = world.post("org", f"/api/decisions/{did}:finalize", {
        "outcome_option_id": a, "rationale": "Only ballot cast so far", "low_participation_reason": "Holiday week"})
    assert {r["code"] for r in record["reasons"]} == set(codes)


def test_withdrawing_the_only_choice_asks_that_voter_to_review(world, decision):  # noqa: F811
    did, (a, b) = decision("single", ("Alpha", "Bravo"))
    option(world, did, "Charlie", late_action="justify", justification="Same price band")
    vote(world, "p1", did, {a: True})
    world.post("org", f"/api/decisions/{did}/options/{a}:withdraw", {"reason": "Sold out for our dates"})
    mine_ = next(p for p in seen(world, did)["participation"]["people"] if p["user_id"] == str(world.users["p1"].id))
    assert mine_["status"] == "needs_review"


def test_editing_an_option_does_not_claim_it_was_checked_again(world, decision):  # noqa: F811
    did, (a, _) = decision("single", start=False)
    world.post("org", f"/api/decisions/{did}/options/{a}:revise", {
        "title": "Pinehurst", "kind": "destination", "source_name": "Resort quote", "price_amount": "1800.00",
        "price_basis": "per_person", "source_checked_at": "2026-01-15T12:00:00Z"})
    world.post("org", f"/api/decisions/{did}/options/{a}:revise", {
        "title": "Pinehurst Resort", "kind": "destination", "source_name": "Resort quote", "price_amount": "1800.00",
        "price_basis": "per_person"})
    assert seen(world, did)["options"][0]["source_checked_at"].startswith("2026-01-15")


def test_vote_rows_cannot_be_altered_and_the_audit_holds_their_fingerprint(world, decision):  # noqa: F811
    did, (a, b) = decision("single")
    vote(world, "p1", did, {a: True})
    for statement in ("UPDATE vote_responses SET ballot = '{}'::jsonb", "DELETE FROM vote_responses"):
        with pytest.raises(DBAPIError, match="append-only"), world.db.begin_nested():
            world.db.execute(text(statement))
    logged = world.db.scalars(select(AuditEvent).where(AuditEvent.action == "decision.voted",
                                                       AuditEvent.scope == f"trip:{world.trip_id}")).all()
    assert logged and all(len(e.data.get("fingerprint", "")) == 64 for e in logged)
    vote(world, "p1", did, {b: True})  # revising still works


# ---------------------------------------------------------------- money

def owing(world, who="p1", due=-3):  # noqa: F811
    allocate(world, commitment(world, deposit_amount="0", deposit_due=None, balance_due=day(due)))
    return mine(world, who)["obligations"][0]


def overdue_names(world):  # noqa: F811
    return {r["participant_id"] for r in world.get("org", "/payment-reminders") if r["overdue"]}


def test_disputing_a_token_payment_does_not_hide_an_overdue_debt(world):  # noqa: F811
    o = owing(world)
    token = pay(world, "p1", o, "0.01")
    decide(world, "p1", token, "dispute", reason="Wrong amount recorded")
    assert world.pid("p1") in overdue_names(world)
    assert float(world.get("org", "/finance")["totals"]["overdue"]) >= 2400 / 12 * 12 - 1


def test_a_dispute_cannot_be_reopened_after_it_is_settled(world):  # noqa: F811
    o = owing(world, due=30)
    payment = pay(world, "p1", o, "10.00")
    decide(world, "p1", payment, "dispute", reason="Sent to the wrong person")
    task = next(p for p in mine(world, "p1")["payments"] if p["id"] == payment["id"])
    queue = world.get("org", "/finance")["disputes"]
    world.post("org", f"/api/resolution-tasks/{queue[0]['id']}:resolve", {"outcome": "reject", "reason": "Never arrived"}, 200)
    decide(world, "p1", task, "dispute", expect=409, reason="Disputing again")


def test_confirming_after_a_dispute_cannot_collect_more_than_owed(world):  # noqa: F811
    o = owing(world, due=30)
    first = pay(world, "p1", o, o["balance"])
    decide(world, "p1", first, "dispute", reason="Not sure it went through")
    pay(world, "p1", o, o["balance"], expect=422)


def test_a_cancelled_estimate_never_becomes_a_debt(world):  # noqa: F811
    cid = commitment(world, status="estimated", deposit_amount="0", deposit_due=None, balance_due=day(-3))
    allocate(world, cid)
    world.post("org", f"/api/commitments/{cid}:cancel", {"retained_amount": "0", "reason": "Trip plan changed"}, 204)
    daily_status_check(world.db)
    o = mine(world, "p1")["obligations"][0]
    assert o["status"] not in ("due", "overdue") and world.pid("p1") not in overdue_names(world)
    pay(world, "p1", o, "5.00", expect=409)


def test_a_credit_then_a_cancellation_leaves_nobody_owed_money_they_never_paid(world):  # noqa: F811
    cid = commitment(world, deposit_amount="0", deposit_due=None)
    allocate(world, cid)
    o = mine(world, "p1")["obligations"][0]
    world.post("org", f"/api/obligations/{o['id']}/adjustments", {"kind": "loyalty_offset", "amount": "20.00", "reason": "Member rate"}, 204)
    world.post("org", f"/api/commitments/{cid}:cancel", {"retained_amount": "0", "reason": "Lodge closed"}, 204)
    change = next(c for c in world.get("org", "/finance/changes") if c["commitment_id"] == cid)
    preview = world.post("org", f"/api/commitments/{cid}:allocate", {**change["allocation"], "dry_run": True}, 200)
    allocate(world, cid, **{k: v for k, v in change["allocation"].items() if k != "method" and v},
             method=change["allocation"]["method"], effect_id=preview["effect_id"], reason="Booking cancelled")
    totals = mine(world, "p1")["totals"]
    assert float(totals["balance"]) == 0


def test_exact_amounts_must_be_whole_cents(world):  # noqa: F811
    cid = commitment(world, amount="100.00", deposit_amount="0", deposit_due=None)
    three = [world.pid(p) for p in ("p1", "p2", "p3")]
    allocate(world, cid, method="exact", participant_ids=three, expect=422,
             values=dict(zip(three, ("33.333", "33.333", "33.334"))))


def test_one_golfers_overpayment_does_not_hide_anothers_unpaid_share(world):  # noqa: F811
    pair = [world.pid("p1"), world.pid("p2")]
    cid = commitment(world, amount="200.00", deposit_amount="0", deposit_due=None)
    allocate(world, cid, method="selected", participant_ids=pair)
    for who in ("p1", "p2"):
        decide(world, "org", pay(world, who, mine(world, who)["obligations"][0], "100.00"))
    swapped = {"method": "selected", "participant_ids": [world.pid("p1"), world.pid("p3")]}
    preview = world.post("org", f"/api/commitments/{cid}:allocate", {**swapped, "dry_run": True}, 200)
    allocate(world, cid, **swapped, effect_id=preview["effect_id"], reason="P3 takes P2's place")
    booking = next(b for b in world.get("org", "/finance")["commitments"] if b["id"] == cid)
    assert float(booking["exposed"]) == 100


@pytest.mark.parametrize("field,value", [("method_label", "Visa 4111 1111 1111 1111"), ("reference", "acct 123456789 routing 021000021")])
def test_card_and_account_numbers_are_refused_in_every_payment_field(world, field, value):  # noqa: F811
    o = owing(world, due=30)
    pay(world, "p1", o, "5.00", expect=422, **{field: value})


def test_an_unpaid_deposit_is_a_risk_even_before_the_cost_is_split(world):  # noqa: F811
    cid = commitment(world, deposit_due=day(2))
    booking = next(b for b in world.get("org", "/finance")["commitments"] if b["id"] == cid)
    assert booking["risk"] and "deposit" in booking["risk"].lower()


def test_a_reminder_does_not_call_upcoming_money_overdue(world):  # noqa: F811
    cid = commitment(world, deposit_due=day(-2), balance_due=day(5))
    allocate(world, cid)
    row = next(r for r in world.get("org", "/payment-reminders") if r["participant_id"] == world.pid("p1"))
    assert (row["amount"], row["overdue_amount"]) == ("200.00", "50.00")


def test_a_repeated_adjustment_request_is_applied_once(world):  # noqa: F811
    o = owing(world, due=30)
    body = {"kind": "waiver", "amount": "10.00", "reason": "Organizer gesture", "request_id": str(uuid4())}
    for _ in range(2):
        world.post("org", f"/api/obligations/{o['id']}/adjustments", body, 204)
    assert float(mine(world, "p1")["totals"]["owed"]) == 190


# ---------------------------------------------------------------- access, durability, audit

def test_access_can_still_be_revoked_after_the_trip_is_confirmed(world):  # noqa: F811
    world.trip_row.status = "confirmed"
    world.db.commit()
    world.call("PATCH", "org", f"/participants/{world.pid('co')}/role", 200, json={"role": "player"})
    world.call("DELETE", "org", f"/participants/{world.pid('fin')}", 200)
    world.get("fin", "/finance", 403)
    world.post("org", "/participants", {"user_id": str(world.users["outsider"].id), "role": "player"}, 409)  # adding stays closed


def test_a_trip_cannot_complete_while_a_round_is_still_live(world, golf):  # noqa: F811
    rid = golf()
    world.trip_row.status = "in_progress"
    world.db.commit()
    response = world.call("PATCH", "org", "/status", 409, json={"status": "completed"})
    assert "Day one" in response.text
    assert statuses(sync(world, "p1", rid, event(world, "p1", 1, 4)))[0][0] == "accepted"


def test_removing_an_invitation_is_audited(world):  # noqa: F811
    made = world.post("org", "/invitations", {"invited_email": "new@example.com"}, 201)
    world.call("DELETE", "org", f"/invitations/{made['id']}", 200)
    assert world.db.scalars(select(AuditEvent).where(AuditEvent.action == "invitation.revoked")).all()


# ---------------------------------------------------------------- plan and play

def test_a_round_still_in_setup_says_whether_this_phone_may_score_it_later(world, golf):  # noqa: F811
    rid = golf(start=False)
    assert world.get("p1", f"/api/rounds/{rid}")["scorable"] is True
    assert world.get("p5", f"/api/rounds/{rid}")["scorable"] is False


def scored(world, golf, games):  # noqa: F811
    rid = golf(games)
    sync(world, "p1", rid, event(world, "p1", 1, 4), event(world, "p2", 1, 5))
    return rid


@pytest.mark.parametrize("change", ["type", "tie", "teams"])
def test_rules_for_played_holes_cannot_be_changed_by_a_later_version(world, golf, change):  # noqa: F811
    match = {"key": "m", "type": "match", "title": "Match"}
    rid = scored(world, golf, (match,))
    four = dict(FOUR)
    games = [dict(match)]
    if change == "type":
        games[0]["type"] = "skins"
    elif change == "tie":
        games[0]["tie"] = "countback"
    else:
        four = {"p1": ("B", 1), "p2": ("A", 1), "p3": ("B", 2), "p4": ("A", 2)}
    world.post("org", f"/api/rounds/{rid}/ruleset-versions", {
        "players": players(world, four), "games": games, "effective_from_hole": 10, "reason": "Changing the format"},
               422 if change == "type" else 409)


def test_declining_frees_the_bed(world):  # noqa: F811
    rid = world.post("co", "/resources", {"kind": "room", "place": "Lodge", "name": "101", "room_type": "shared", "capacity": 2}, 201)["id"]
    world.call("PUT", "co", f"/api/resources/{rid}/assignments", 204,
               json={"assignments": [{"participant_id": world.pid(p)} for p in ("p1", "p2")]})
    world.call("PATCH", "p2", "/rsvp", 200, json={"status": "declined"})
    world.call("DELETE", "org", f"/participants/{world.pid('p1')}", 200)
    assert world.get("co", "/resources")[0]["occupied"] == 0


def test_one_room_per_property_ignores_capitals(world):  # noqa: F811
    ids = [world.post("co", "/resources", {"kind": "room", "place": place, "name": n, "room_type": "shared", "capacity": 2}, 201)["id"]
           for place, n in (("Pine Lodge", "101"), ("pine lodge", "102"))]
    seat = {"assignments": [{"participant_id": world.pid("p1")}]}
    world.call("PUT", "co", f"/api/resources/{ids[0]}/assignments", 204, json=seat)
    world.call("PUT", "co", f"/api/resources/{ids[1]}/assignments", 409, json=seat)


def test_the_waitlist_hears_about_a_place_freed_by_removal(world):  # noqa: F811
    world.call("PATCH", "org", "", 200, json={"capacity": 13})
    world.call("PATCH", "p1", "/rsvp", 200, json={"status": "interested"})
    world.call("PATCH", "org", "", 200, json={"capacity": 12})
    assert world.call("PATCH", "p1", "/rsvp", 200, json={"status": "confirmed"}).json()["rsvp_status"] == "waitlisted"
    world.db.execute(text("DELETE FROM outbox_events"))
    world.call("DELETE", "org", f"/participants/{world.pid('p2')}", 200)
    kinds = world.db.execute(text("SELECT payload->>'kind' FROM outbox_events WHERE payload->>'user_id' = :u"),
                             {"u": str(world.users["p1"].id)}).scalars().all()
    assert "waitlist_open" in kinds
