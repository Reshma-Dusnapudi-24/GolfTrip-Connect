"""Commit and Pay: obligations, privacy, payments, disputes, exposure and closing."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal as D
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.main import app
from app.modules.finance.models import ObligationEntry, PaymentRecord
from app.modules.finance.service import daily_status_check, overview
from app.modules.notifications.models import OutboxEvent
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import GOLFERS, world  # noqa: F401

TODAY = date.today()


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


def commitment(world, **kw):
    body = {"vendor": "Pine Lodge", "description": "Lodge", "category": "lodging", "amount": "2400.00",
            "deposit_amount": "600.00", "deposit_due": day(5), "balance_due": day(40)} | kw
    if "recipient_user_id" not in kw:
        body["recipient_user_id"] = str(world.users["org"].id)
    return world.post("org", "/cost-commitments", body, 201)["id"]


def allocate(world, cid, who="org", expect=200, **kw):
    return world.post(who, f"/api/commitments/{cid}:allocate", {"method": "equal", "dry_run": False} | kw, expect)


def mine(world, who):
    return world.get(who, "/finance/me")


def pay(world, who, obligation, amount, expect=201, **kw):
    return world.post(who, f"/api/obligations/{obligation['id']}/payment-records", {
        "idempotency_key": str(uuid4()), "amount": amount, "paid_on": day(0), "method_label": "Venmo"} | kw, expect)


def decide(world, who, payment, action="confirm", expect=200, reason=None):
    return world.post(who, f"/api/payment-records/{payment['id']}:confirm", {"action": action, "reason": reason}, expect)


def messages(world, name):
    return [e.payload["title"] for e in world.db.scalars(select(OutboxEvent).where(OutboxEvent.topic == "notification"))
            if e.payload["user_id"] == str(world.users[name].id)]


# ---------------------------------------------------------------- obligations

def test_every_confirmed_golfer_gets_an_itemized_obligation(world):
    allocate(world, commitment(world))
    for name in GOLFERS:  # 2400 / 12 = 200, a quarter of it as deposit
        me = mine(world, name)
        assert me["totals"]["owed"] == "200.00"
        assert [(o["component"], o["owed"]) for o in me["obligations"]] == [("deposit", "50.00"), ("balance", "150.00")]
        assert me["obligations"][0]["recipient"] == "Org Golfer" and me["obligations"][0]["due_date"] == day(5)
        assert "does not hold" in me["notice"]
    assert mine(world, "p1")["obligations"][0]["status"] == "due"
    assert mine(world, "p1")["obligations"][1]["status"] == "confirmed"
    view = world.get("org", "/finance")
    assert not any(p["missing"] for p in view["people"]) and view["totals"]["unallocated"] == "0.00"


def test_missing_and_exempt_golfers_are_visible(world):
    cid = commitment(world)
    world.post("org", "/obligation-exemptions", {"participant_id": world.pid("cap"), "reason": "Coaching the group"}, 204)
    allocate(world, cid, method="selected", participant_ids=[world.pid(n) for n in GOLFERS if n not in ("cap", "p8")])
    people = {p["name"]: p for p in world.get("fin", "/finance")["people"]}
    assert people["P8 Golfer"]["missing"] and not people["Cap Golfer"]["missing"]
    assert people["Cap Golfer"]["exemption"] == "Coaching the group"
    assert mine(world, "cap")["exemption"] == "Coaching the group"


def test_dry_run_changes_nothing(world):
    cid = commitment(world)
    effect = allocate(world, cid, dry_run=True)
    assert effect["total"] == "2400.00" and not effect["applied"]
    assert mine(world, "p1")["obligations"] == []


def test_reallocation_needs_the_exact_preview_and_a_reason(world):
    cid = commitment(world)
    allocate(world, cid)
    world.post("org", f"/api/commitments/{cid}/entries", {"kind": "cost", "amount": "120.00", "reason": "Resort fee added"}, 204)
    assert mine(world, "p1")["totals"]["owed"] == "200.00"  # nothing moves silently
    assert world.get("org", "/finance")["changes_to_review"] == 1
    allocate(world, cid, expect=409, reason="Resort fee")
    allocate(world, cid, expect=409, effect_id="wrong", reason="Resort fee")
    preview = allocate(world, cid, dry_run=True)
    assert {r["change"] for r in preview["rows"]} == {"10.00"}
    allocate(world, cid, expect=422, effect_id=preview["effect_id"])
    allocate(world, cid, effect_id=preview["effect_id"], reason="Resort fee added")
    assert mine(world, "p1")["totals"]["owed"] == "210.00"
    history = world.get("p1", f"/api/obligations/{mine(world, 'p1')['obligations'][1]['id']}/history")
    assert [e["kind"] for e in history["entries"]] == ["allocation", "reallocation"]


def test_roster_change_is_previewed_not_applied(world):
    allocate(world, commitment(world))
    what_if = world.get("org", f"/finance/changes?remove={world.pid('p8')}")
    gone = next(r for r in what_if[0]["rows"] if r["name"] == "P8 Golfer")
    stay = next(r for r in what_if[0]["rows"] if r["name"] == "P1 Golfer")
    assert gone["after"] == "0" or D(gone["after"]) == 0
    assert stay["after"] == "218.19" or stay["after"] == "218.18"  # 2400 / 11
    assert world.get("org", "/finance/changes") == []
    assert mine(world, "p1")["totals"]["owed"] == "200.00"


def test_room_type_nights_and_rounds_come_from_the_plan(world):
    rooms = {}
    for name, kind, people in (("A", "private", ["p1"]), ("B", "shared", ["p2", "p3"])):
        rooms[name] = world.post("org", "/resources", {"kind": "room", "place": "Lodge", "name": {"A": "101", "B": "102"}[name],
                                                        "room_type": kind, "capacity": 2}, 201)["id"]
        world.call("PUT", "org", f"/api/resources/{rooms[name]}/assignments", 204, json={
            "assignments": [{"participant_id": world.pid(p), "nights": 1 if p == "p3" else None} for p in people]})
    three = [world.pid(p) for p in ("p1", "p2", "p3")]
    cid = commitment(world, amount="400.00", deposit_amount="0", deposit_due=None)

    def shares(**kw):
        rows = allocate(world, cid, dry_run=True, participant_ids=three, **kw)["rows"]
        return [D(r["after"]) for r in rows]
    # weights 2:1:1 of 400; nights 3:3:1 of 400 (trip is three nights)
    assert shares(method="room_type", room_weights={"private": "2", "shared": "1"}) == [200, 100, 100]
    assert shares(method="nights") == [D("171.43"), D("171.43"), D("57.14")]
    for people in ([], [world.pid("p1")]):
        world.post("org", "/itinerary", {"kind": "round", "title": "Round", "starts_at": "2027-05-01T08:00:00-04:00",
                                         "time_zone": "America/New_York", "participant_ids": people}, 201)
    assert shares(method="rounds") == [200, 100, 100]
    allocate(world, cid, dry_run=True, method="room_type", participant_ids=three, room_weights={"shared": "1"}, expect=422)


# ---------------------------------------------------------------- privacy

def test_a_player_never_sees_another_players_money(world):
    cid = commitment(world)
    allocate(world, cid)
    other = mine(world, "p2")["obligations"][0]
    for url in ("/finance", "/finance/changes", "/finance/export", "/payment-reminders"):
        world.get("p1", url, 403)
    world.get("p1", f"/api/obligations/{other['id']}/history", 403)
    pay(world, "p1", other, "50.00", expect=403)
    payment = pay(world, "p2", other, "50.00", evidence="Receipt photo in my email")
    decide(world, "p1", payment, expect=403)
    decide(world, "p1", payment, "dispute", 403, "Not my payment")
    world.get("p1", f"/api/payment-records/{payment['id']}/evidence", 403)
    assert "P2" not in world.client.get(world.trip + "/finance/me", headers=_auth(world, "p1")).text


def _auth(world, who):
    from app.core.security import create_access_token
    return {"Authorization": f"Bearer {create_access_token(world.users[who].id)}"}


@pytest.mark.parametrize("who", ["guest", "spec", "outsider"])
def test_guests_spectators_and_strangers_get_no_financial_data(world, who):
    cid = commitment(world)
    allocate(world, cid)
    obligation = mine(world, "p1")["obligations"][0]
    for url in ("/finance", "/finance/me", "/finance/me/statement", "/finance/export", "/finance/changes",
                "/payment-reminders", f"/api/obligations/{obligation['id']}/history"):
        world.get(who, url, 403)
    pay(world, who, obligation, "1.00", expect=403)
    allocate(world, cid, who=who, expect=403, dry_run=True)


def test_co_organizer_and_player_cannot_manage_costs(world):
    cid = commitment(world)
    for who in ("co", "cap", "p1"):
        world.post(who, "/cost-commitments", {"vendor": "Vendor", "description": "Bus", "category": "transport", "amount": "5", "balance_due": day(30)}, 403)
        allocate(world, cid, who=who, expect=403)
        world.post(who, ":reconcile-financials", {}, 403)


def test_no_route_turns_games_into_money(world):
    paths = [r for r in app.openapi()["paths"]]
    money = [p for p in paths if any(w in p for w in ("obligation", "commitment", "payment", "finance"))]
    assert money and not any(w in p for p in money for w in ("game", "score", "round", "skins"))


# ---------------------------------------------------------------- payments

def test_a_claim_is_not_a_payment_until_confirmed(world):
    allocate(world, commitment(world))
    first = mine(world, "p1")["obligations"][0]
    payment = pay(world, "p1", first, "20.00")
    after = mine(world, "p1")["obligations"][0]
    assert (after["paid"], after["pending"], after["balance"], after["status"]) == ("0.00", "20.00", "50.00", "due")
    assert D(world.get("org", "/finance")["totals"]["paid"]) == 0
    assert "P1 Golfer recorded a payment of $20.00" in messages(world, "org")
    decide(world, "org", payment)
    after = mine(world, "p1")["obligations"][0]
    assert (after["paid"], after["balance"], after["status"]) == ("20.00", "30.00", "partially_paid")
    decide(world, "org", payment, expect=409)
    history = world.get("p1", f"/api/obligations/{first['id']}/history")["transitions"]
    assert [t["to"] for t in history] == ["due", "partially_paid"]
    assert history[-1]["by"] == "Org Golfer" and history[-1]["evidence"] == f"payment:{payment['id']}"


def test_one_payment_can_cover_several_items_but_never_more_than_owed(world):
    allocate(world, commitment(world))
    deposit, balance = mine(world, "p1")["obligations"]
    split = [{"obligation_id": deposit["id"], "amount": "50.00"}, {"obligation_id": balance["id"], "amount": "30.00"}]
    pay(world, "p1", deposit, "90.00", expect=422, allocations=split)
    pay(world, "p1", deposit, "80.00", allocations=split)
    pay(world, "p1", deposit, "0.01", expect=422)  # the pending payment already covers it
    pay(world, "p1", balance, "120.01", expect=422)
    pay(world, "p1", balance, "120.00")


def test_retry_with_the_same_key_records_once(world):
    allocate(world, commitment(world))
    item, key = mine(world, "p1")["obligations"][0], str(uuid4())
    a = pay(world, "p1", item, "10.00", idempotency_key=key)
    b = pay(world, "p1", item, "10.00", idempotency_key=key)
    assert a["id"] == b["id"] and mine(world, "p1")["totals"]["pending"] == "10.00"
    pay(world, "p1", item, "11.00", idempotency_key=key, expect=409)


@pytest.mark.parametrize("field", ["reference", "evidence"])
@pytest.mark.parametrize("value", ["card 4242 4242 4242 4242", "4111111111111111", "DE89 3704 0044 0532 0130 00"])
def test_payment_credentials_are_refused(world, field, value):
    allocate(world, commitment(world))
    pay(world, "p1", mine(world, "p1")["obligations"][0], "10.00", expect=422, **{field: value})


def test_evidence_is_encrypted_and_access_is_audited(world):
    assert settings.FINANCE_ENCRYPTION_KEY
    allocate(world, commitment(world))
    payment = pay(world, "p1", mine(world, "p1")["obligations"][0], "10.00", evidence="Confirmation AB12")
    stored = world.db.scalar(select(PaymentRecord.evidence_cipher).where(PaymentRecord.id == payment["id"]))
    assert "AB12" not in stored
    assert world.get("org", f"/api/payment-records/{payment['id']}/evidence") == {"evidence": "Confirmation AB12"}
    seen = world.db.scalar(text("select count(*) from audit_events where action='payment.evidence_viewed' and object_id=:i"),
                           {"i": payment["id"]})
    assert seen == 1


def test_nobody_approves_their_own_payment_to_someone_else(world):
    allocate(world, commitment(world))
    payment = pay(world, "fin", mine(world, "fin")["obligations"][0], "50.00")
    decide(world, "fin", payment, expect=403)
    decide(world, "org", payment)
    own = pay(world, "org", mine(world, "org")["obligations"][0], "50.00")
    decide(world, "org", own)  # the organizer is the recipient of their own share


def test_dispute_keeps_both_statements_and_blocks_the_status(world):
    allocate(world, commitment(world))
    item = mine(world, "p1")["obligations"][0]
    payment = pay(world, "p1", item, "50.00")
    decide(world, "org", payment, "reject", 422)
    decide(world, "org", payment, "reject", reason="Nothing arrived in Venmo")
    decide(world, "p1", payment, "dispute", reason="Venmo shows it completed")
    assert mine(world, "p1")["obligations"][0]["status"] == "disputed"
    task = world.get("org", "/finance")["disputes"][0]
    said = [a["statement"] for a in task["assertions"]]
    assert "Paid $50.00" in said[0] and said[1:] == ["Nothing arrived in Venmo", "Venmo shows it completed"]
    world.post("p1", f"/api/resolution-tasks/{task['id']}:resolve", {"outcome": "confirm", "reason": "I say so"}, 403)
    world.post("org", f"/api/resolution-tasks/{task['id']}:resolve", {"outcome": "confirm", "reason": "Found it, thanks"})
    assert mine(world, "p1")["obligations"][0]["status"] == "paid"
    world.post("org", f"/api/resolution-tasks/{task['id']}:resolve", {"outcome": "reject", "reason": "Changed mind"}, 409)


def test_a_wrong_confirmation_is_corrected_by_a_new_record(world):
    allocate(world, commitment(world))
    item = mine(world, "p1")["obligations"][0]
    payment = pay(world, "p1", item, "50.00")
    decide(world, "org", payment)
    world.post("org", f"/api/payment-records/{payment['id']}:reverse", {"reason": "Bank returned it"}, 204)
    after = mine(world, "p1")
    assert after["obligations"][0]["balance"] == "50.00" and after["obligations"][0]["status"] == "due"
    assert sorted(D(p["amount"]) for p in after["payments"]) == [-50, 50]
    world.post("org", f"/api/payment-records/{payment['id']}:reverse", {"reason": "Bank returned it"}, 409)


def test_credit_then_refund_keeps_the_original_obligation(world):
    allocate(world, commitment(world))
    item = mine(world, "p1")["obligations"][0]
    decide(world, "org", pay(world, "p1", item, "50.00"))
    url = f"/api/obligations/{item['id']}/adjustments"
    world.post("org", url, {"kind": "refund", "amount": "50.01", "reason": "Too much"}, 422)
    world.post("org", url, {"kind": "cancellation_credit", "amount": "50.00", "reason": "Had to drop out"}, 204)
    assert mine(world, "p1")["obligations"][0]["balance"] == "-50.00"
    world.post("fin", url, {"kind": "refund", "amount": "50.00", "reason": "Sent back by Venmo"}, 204)
    after = mine(world, "p1")["obligations"][0]
    assert (after["charged"], after["adjusted"], after["balance"], after["status"]) == ("50.00", "-50.00", "0.00", "refunded")
    world.post("p1", url, {"kind": "waiver", "amount": "1.00", "reason": "Please"}, 403)


@pytest.mark.parametrize("statement", [
    "update obligation_entries set amount = 0", "delete from obligation_entries",
    "delete from obligation_transitions", "update payment_records set amount = 1", "delete from payment_records",
    "update payment_allocations set amount = 1"])
def test_the_database_refuses_to_rewrite_history(world, statement):
    allocate(world, commitment(world))
    pay(world, "p1", mine(world, "p1")["obligations"][0], "10.00")
    with pytest.raises(DBAPIError, match="append-only|not allowed|immutable"), world.db.begin_nested():
        world.db.execute(text(statement))


# ---------------------------------------------------------------- reminders, exposure, worker

def test_reminders_are_previewed_and_skip_paid_golfers(world):
    allocate(world, commitment(world))
    decide(world, "org", pay(world, "p1", mine(world, "p1")["obligations"][0], "50.00"))
    pay(world, "p2", mine(world, "p2")["obligations"][0], "50.00")
    rows = {r["name"]: r for r in world.get("org", "/payment-reminders")}
    assert "P1 Golfer" not in rows and "P2 Golfer" not in rows and len(rows) == 10
    row = rows["P3 Golfer"]
    assert (row["amount"], row["due_date"], row["overdue"]) == ("50.00", day(5), False) and row["consequence"]
    world.post("org", "/payment-reminders", {"participant_ids": [world.pid("p1")]}, 409)
    assert world.post("org", "/payment-reminders", {"participant_ids": [world.pid("p3")]}) == {"sent": 1}
    assert world.post("org", "/payment-reminders", {"participant_ids": [world.pid("p3")]}) == {"sent": 0}  # once a day


def test_exposure_matches_the_ledger(world):
    cid = commitment(world)
    allocate(world, cid)
    world.post("org", f"/api/commitments/{cid}/vendor-payments", {"amount": "600.00", "paid_on": day(0)}, 201)
    decide(world, "org", pay(world, "p1", mine(world, "p1")["obligations"][0], "50.00"))
    pay(world, "p2", mine(world, "p2")["obligations"][0], "50.00")  # a claim must not reduce exposure
    b = world.get("org", "/finance")["commitments"][0]
    assert (b["collected"], b["exposed"], b["fronted"], b["unpaid_deposits"]) == ("50.00", "2350.00", "550.00", "550.00")
    assert "Deposits still unpaid" in b["risk"]
    assert len(b["unpaid_deposit_by"]) == 12 - 1  # everyone whose deposit is not fully confirmed


def test_worker_marks_overdue_once_and_tells_only_the_golfer(world):
    allocate(world, commitment(world, deposit_due=day(20)))
    world.db.execute(text("update cost_commitments set deposit_due = :d where trip_id = :t"),
                     {"d": TODAY - timedelta(days=2), "t": world.trip_id})
    world.db.expire_all()
    daily_status_check(world.db)
    daily_status_check(world.db)
    assert mine(world, "p1")["obligations"][0]["status"] == "overdue"
    assert messages(world, "p1").count("$50.00 for Lodge is overdue") == 1
    assert world.get("org", "/finance")["totals"]["overdue"] == "600.00"
    moves = world.get("p1", f"/api/obligations/{mine(world, 'p1')['obligations'][0]['id']}/history")["transitions"]
    assert moves[-1] | {"at": 0} == {"from": "confirmed", "to": "overdue", "reason": "Due date check", "evidence": None,
                                     "by": "Scheduled check", "at": 0}


def test_estimates_cannot_be_paid_until_confirmed(world):
    cid = commitment(world, status="estimated")
    allocate(world, cid)
    item = mine(world, "p1")["obligations"][0]
    assert item["status"] == "estimated"
    pay(world, "p1", item, "10.00", expect=409)
    world.post("org", f"/api/commitments/{cid}:confirm", None, 204)
    assert mine(world, "p1")["obligations"][0]["status"] == "due"


# ---------------------------------------------------------------- reconciliation

def settle_everything(world):
    cid = commitment(world, amount="1200.00", deposit_amount="0", deposit_due=None)
    world.post("org", f"/api/commitments/{cid}/entries",
               {"kind": "organizer_funded", "amount": "0.60", "reason": "Rounding covered"}, 204)
    allocate(world, cid)
    world.post("org", f"/api/commitments/{cid}/vendor-payments", {"amount": "1200.00", "paid_on": day(0)}, 201)
    for name in GOLFERS:
        item = mine(world, name)["obligations"][0]
        decide(world, "org", pay(world, name, item, item["balance"]))
    return cid


def test_close_is_blocked_until_variance_is_within_tolerance(world):
    settle_everything(world)
    result = world.post("org", ":reconcile-financials", {})
    assert D(result["variance"]) == 0 and result["can_close"] and result["cost"] == "1200.00"
    world.post("org", ":reconcile-financials", {"close": True}, 409)  # the trip is not completed yet
    world.trip_row.status = "completed"
    world.db.commit()
    world.post("fin", ":reconcile-financials", {"close": True}, 403)
    extra = commitment(world, amount="1.01", deposit_amount="0", deposit_due=None, description="Tip")
    allocate(world, extra, method="selected", participant_ids=[world.pid("p1")])
    world.post("org", f"/api/commitments/{extra}/vendor-payments", {"amount": "1.01", "paid_on": day(0)}, 201)
    blocked = world.post("org", ":reconcile-financials", {"close": True}, 409)["detail"]
    assert "$1.01 is unexplained; the limit is $1.00" in blocked
    item = mine(world, "p1")["obligations"][-1]
    world.post("org", f"/api/obligations/{item['id']}/adjustments", {"kind": "waiver", "amount": "0.01", "reason": "One cent"}, 204)
    assert world.post("org", ":reconcile-financials", {"close": True})["closed"]
    assert world.get("org", "")["status"] == "closed"
    pay(world, "p1", item, "1.00", expect=409)
    world.post("org", "/cost-commitments", {"vendor": "Late", "description": "Late", "category": "other", "amount": "5", "balance_due": day(30)}, 409)


def test_open_claims_block_closing(world):
    allocate(world, commitment(world))
    pay(world, "p1", mine(world, "p1")["obligations"][0], "10.00")
    blockers = " ".join(world.post("org", ":reconcile-financials", {})["blockers"])
    assert "1 payment(s) waiting" in blockers and "unexplained" in blockers


def test_cancelled_booking_keeps_only_what_the_vendor_retains(world):
    cid = commitment(world)
    allocate(world, cid)
    world.post("org", f"/api/commitments/{cid}:cancel", {"retained_amount": "600.00", "reason": "Hurricane warning"}, 204)
    assert mine(world, "p1")["totals"]["owed"] == "200.00"
    preview = allocate(world, cid, dry_run=True)
    allocate(world, cid, effect_id=preview["effect_id"], reason="Booking cancelled")
    assert mine(world, "p1")["totals"]["owed"] == "50.00"


def test_exports_are_formula_safe(world):
    allocate(world, commitment(world, description="=HYPERLINK(1)"))
    for who, url in (("org", "/finance/export"), ("p1", "/finance/me/statement")):
        r = world.call("GET", who, url, 200)
        assert "'=HYPERLINK(1)" in r.text and ",=HYPERLINK" not in r.text
    assert "P2 Golfer" not in world.call("GET", "p1", "/finance/me/statement", 200).text


def test_only_dollars_and_locked_currency(world):
    world.post("org", "/cost-commitments", {"vendor": "Vendor", "description": "Bus", "category": "transport",
                                            "amount": "5", "currency": "EUR", "balance_due": day(30)}, 422)
    commitment(world)
    world.call("PATCH", "org", "", 409, json={"currency": "EUR"})


def test_ledger_entries_sum_to_what_is_owed(world):
    allocate(world, commitment(world, amount="1000.01", deposit_amount="333.33"))
    assert sum(world.db.scalars(select(ObligationEntry.amount))) == D("1000.01")


def test_the_money_page_does_not_reread_a_person_for_every_row(world):
    for n in range(3):
        allocate(world, commitment(world, description=f"Lodge {n}"))
    trip_id, organizer = UUID(world.trip.rsplit("/", 1)[1]), world.users["org"].id
    reads = []

    def note(connection, cursor, statement, *args):
        if "FROM users" in statement:
            reads.append(statement)

    # A new session: the test's own one keeps every user in memory and would hide repeated reads.
    with Session(bind=world.db.connection(), join_transaction_mode="create_savepoint") as db:
        event.listen(db.connection(), "before_cursor_execute", note)
        view = overview(db, trip_id, organizer)
    assert sum(len(p["obligations"]) for p in view["people"]) == 72
    assert len(reads) < 12, len(reads)


def test_a_golfer_ahead_of_utc_can_record_a_payment_made_today(world, monkeypatch):  # noqa: F811
    """Just after midnight in India the server's UTC date is still yesterday."""
    allocate(world, commitment(world))
    item = mine(world, "p1")["obligations"][0]
    evening = datetime(2026, 6, 10, 19, 30, tzinfo=timezone.utc)  # 11 June, 01:00 in India
    monkeypatch.setattr("app.modules.finance.ledger.utc_now", lambda: evening)
    pay(world, "p1", item, "10.00", paid_on="2026-06-11")
    pay(world, "p1", item, "10.00", paid_on="2026-06-12", expect=422)


def test_the_preview_says_when_a_reason_will_be_required(world):  # noqa: F811
    cid = commitment(world)
    spec = {"method": "equal"}
    assert world.post("org", f"/api/commitments/{cid}:allocate", spec, 200)["needs_reason"] is False
    allocate(world, cid)
    again = world.post("org", f"/api/commitments/{cid}:allocate", spec, 200)
    assert again["changes_existing"] is False and again["needs_reason"] is True
    world.post("org", f"/api/commitments/{cid}:allocate", spec | {"dry_run": False, "effect_id": again["effect_id"]}, 422)
