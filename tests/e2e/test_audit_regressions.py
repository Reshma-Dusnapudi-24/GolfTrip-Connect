"""Gaps found by independent review, checked through the screens."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from playwright.sync_api import expect

from conftest import PARS, SITE, Person, live_round, make_trip


def round_not_started(golfers):
    org = golfers[0]
    trip, parts = make_trip(golfers, "0.0")
    course = org.post(f"/trips/{trip}/courses", {
        "name": "Early nine", "source": "Synthetic test card", "is_synthetic": True, "tees": [{"name": "White", "rating": "36.0", "slope": 113}],
        "holes": [{"number": i + 1, "par": p, "stroke_index": i + 1} for i, p in enumerate(PARS)]})["id"]
    rid = org.post(f"/trips/{trip}/rounds", {
        "name": "Early round", "course_id": course, "play_date": datetime.now().date().isoformat(),
        "players": [{"participant_id": parts[p.first], "tee": "White", "group": 1} for p in golfers],
        "games": [{"key": "net", "type": "stroke", "title": "Stroke play"}]})["id"]
    return trip, rid, parts


def test_a_phone_that_opened_the_round_before_it_started_can_score_with_no_signal(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, rid, parts = round_not_started([ann, bo])
    with bo.browser(chrome, viewport={"width": 390, "height": 844}) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        expect(page.get_by_text("This round has not started.", exact=False)).to_be_visible()
        page.wait_for_function("navigator.serviceWorker.ready.then(() => true)")
        page.context.set_offline(True)
        ann.post(f"/rounds/{rid}:start")  # the organizer starts while Bo has no signal
        page.reload()
        page.get_by_role("button", name=f"Bo Tester {PARS[0]}", exact=True).click()
        expect(page.get_by_text("1 score saved on this device", exact=False)).to_be_visible()

        page.context.set_offline(False)
        page.goto(f"{SITE}/dashboard")  # leave the round: sending must not depend on staying there
        for _ in range(100):
            stored = [s for s in ann.get(f"/rounds/{rid}")["scores"] if s["player_id"] == parts["Bo"]]
            if stored:
                break
            page.wait_for_timeout(400)
        assert [(s["hole"], s["strokes"]) for s in stored] == [(1, PARS[0])]
        assert "Trips" in page.title() or "Dashboard" in page.title()


def test_decision_status_on_home_and_correcting_a_confirmed_payment(site, chrome):
    org, bo = Person("Ola"), Person("Pat")
    trip, parts = make_trip([org, bo])
    deadline = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    org.post(f"/trips/{trip}/decisions", {"title": "Which weekend?", "method": "single", "deadline": deadline, "time_zone": "UTC"})
    cost = org.post(f"/trips/{trip}/cost-commitments", {"vendor": "Lodge", "description": "Rooms", "category": "lodging",
                                                        "amount": "200.00", "balance_due": future(40)[:10], "recipient_user_id": org.id})["id"]
    org.post(f"/commitments/{cost}:allocate", {"method": "equal", "dry_run": False})
    owed = bo.get(f"/trips/{trip}/finance/me")["obligations"][0]
    paid = bo.post(f"/obligations/{owed['id']}/payment-records", {
        "idempotency_key": "0f9b2a1e-1111-4222-8333-444455556666", "amount": "100.00",
        "paid_on": datetime.now().date().isoformat(), "method_label": "Bank transfer"})
    org.post(f"/payment-records/{paid['id']}:confirm", {"action": "confirm"})

    with org.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}")
        status = page.get_by_role("list", name="Decision status")
        expect(status).to_contain_text("Which weekend?")
        expect(status).to_contain_text("Being prepared")

        page.goto(f"{SITE}/trips/{trip}/money")
        page.get_by_text("1 record", exact=True).click()
        page.get_by_role("button", name="Correct", exact=True).click()
        page.get_by_role("dialog").get_by_label("Explain why").fill("Confirmed by mistake")
        page.get_by_role("button", name="Add correction").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
    assert float(bo.get(f"/trips/{trip}/finance/me")["totals"]["paid"]) == 0


def future(days):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def test_a_golfer_suggests_and_the_organizer_approves(site, chrome):
    org, golfer = Person("Ora"), Person("Pim")
    trip, _ = make_trip([org, golfer])
    did = org.post(f"/trips/{trip}/decisions", {"title": "Where next?", "method": "single", "deadline": future(3), "time_zone": "UTC"})["id"]
    for title in ("North", "South"):
        org.post(f"/trips/{trip}/decision-options", {"decision_id": did, "title": title, "kind": "destination", "source_name": "Quote"})
    org.post(f"/decisions/{did}:open")
    with golfer.browser(chrome, viewport={"width": 390, "height": 844}) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_role("button", name="Suggest an option").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("What are you suggesting?").fill("Sand Valley")
        dialog.get_by_label("Where did you find it?").fill("A friend's trip")
        dialog.get_by_label("Price per golfer (USD), if known").fill("1500")
        dialog.get_by_role("button", name="Send to the organizer").click()
        expect(page.get_by_role("list", name="Suggestions")).to_contain_text("Waiting")
        expect(page.get_by_role("heading", name="Sand Valley")).to_have_count(0)
    with org.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_role("button", name="Approve Sand Valley").click()
        dialog = page.get_by_role("dialog")
        dialog.get_by_label("New deadline").fill((datetime.now() + timedelta(days=6)).strftime("%Y-%m-%dT%H:%M"))
        dialog.get_by_role("button", name="Approve and notify the group").click()
        expect(page.get_by_role("heading", name="Sand Valley")).to_be_visible()
        expect(page.get_by_role("list", name="Suggestions")).to_contain_text("Approved")


def test_due_dates_credit_and_access_review(site, chrome):
    org, golfer = Person("Oto"), Person("Pia")
    group = org.post("/groups", {"name": "Review club"})["id"]
    org.post(f"/groups/{group}/members", {"user_id": golfer.id, "role": "player"})
    trip = org.post("/trips", {"group_id": group, "name": "Review trip"})["id"]
    org.post(f"/trips/{trip}/participants", {"user_id": golfer.id, "role": "player"})
    org.call("PATCH", f"/trips/{trip}/status", {"status": "planning"})
    golfer.call("PATCH", f"/trips/{trip}/rsvp", {"status": "confirmed"})
    cost = org.post(f"/trips/{trip}/cost-commitments", {
        "vendor": "Lodge", "description": "Rooms", "category": "lodging", "amount": "200.00", "deposit_amount": "80.00",
        "deposit_due": future(5)[:10], "balance_due": future(40)[:10], "recipient_user_id": org.id})["id"]
    org.post(f"/commitments/{cost}:allocate", {"method": "equal", "dry_run": False})
    deposit = golfer.get(f"/trips/{trip}/finance/me")["obligations"][0]
    paid = golfer.post(f"/obligations/{deposit['id']}/payment-records", {
        "idempotency_key": "6c2b4a10-aaaa-4bbb-8ccc-1234567890ab", "amount": "40.00",
        "paid_on": datetime.now().date().isoformat(), "method_label": "Cash"})
    org.post(f"/payment-records/{paid['id']}:confirm", {"action": "confirm"})
    org.post(f"/obligations/{deposit['id']}/adjustments", {"kind": "waiver", "amount": "10.00", "reason": "Goodwill"})

    with org.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        page.get_by_role("button", name="Due dates").click()
        dialog = page.get_by_role("dialog")
        later = (datetime.now() + timedelta(days=50)).date().isoformat()
        dialog.get_by_label("Balance due").fill(later)
        dialog.get_by_label("Reason").fill("Vendor moved the date")
        dialog.get_by_role("button", name="Save dates").click()
        expect(dialog).to_have_count(0)
        page.locator("summary", has_text="Pia Tester").click()
        page.get_by_role("button", name="Use $10.00 credit").click()
        dialog.get_by_label("Reason").fill("Agreed with Pia")
        dialog.get_by_role("button", name="Approve transfer").click()
        expect(dialog).to_have_count(0)

        page.goto(f"{SITE}/groups/{group}")
        page.get_by_role("button", name="Remove").click()
        expect(page.get_by_role("group", name="Also end their access to these trips")).to_contain_text("Review trip")
        expect(page.get_by_text("Still owes money on this trip.")).to_be_visible()
        page.get_by_role("button", name="Remove Member").last.click()
        expect(page.get_by_text("Pia Tester")).to_have_count(0)
    mine = org.get(f"/trips/{trip}/finance")
    assert sum(float(o["balance"]) for p in mine["people"] if p["name"] == "Pia Tester" for o in p["obligations"]) == 50.0
    golfer.call("GET", f"/trips/{trip}/finance/me", expect_status=403)


def test_score_list_with_a_keyboard_new_card_and_closure_note(site, chrome):
    org = Person("Kay")
    trip, rid, parts = live_round([org])
    with org.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        other = page.get_by_label("Other score for Kay Tester")
        other.focus()
        other.press("ArrowDown")  # moving through the list must not save anything
        page.wait_for_timeout(600)
        assert org.get(f"/rounds/{rid}")["scores"] == []
        other.press("Tab")  # nor must leaving it
        page.wait_for_timeout(600)
        assert org.get(f"/rounds/{rid}")["scores"] == []
        expect(page.get_by_text("Not saved yet.")).to_be_visible()
        page.get_by_role("button", name="Discard").click()
        expect(page.get_by_text("Not saved yet.")).to_have_count(0)
        other.focus()
        other.press("ArrowDown")
        other.press("Escape")
        expect(page.get_by_text("Not saved yet.")).to_have_count(0)
        other.press("ArrowDown")
        page.get_by_role("button", name="Next hole").click()  # an unconfirmed choice does not follow to another hole
        expect(page.get_by_text("Not saved yet.")).to_have_count(0)
        assert org.get(f"/rounds/{rid}")["scores"] == []
        page.get_by_role("button", name="Previous").click()
        other.focus()
        other.press("ArrowDown")
        other.press("Enter")
        expect(page.get_by_text("All scores sent.")).to_be_visible()
        for _ in range(50):
            if org.get(f"/rounds/{rid}")["scores"]:
                break
            page.wait_for_timeout(200)
        assert len(org.get(f"/rounds/{rid}")["scores"]) == 1

        page.goto(f"{SITE}/trips/{trip}/play")
        page.get_by_role("button", name="New card version of Test nine").click()
        expect(page.get_by_role("dialog")).to_contain_text("New card for Test nine")
        page.get_by_role("button", name="Close").click()
        page.goto(f"{SITE}/trips/{trip}/memories")
        expect(page.get_by_text("Financial closure: not closed yet.")).to_be_visible()
        assert page.title().startswith("Trips: memories")


def together(call, times=6):
    """The same request sent at once; returns the statuses."""
    def send(_):
        try:
            call()
            return "done"
        except AssertionError as refused:
            return "refused" if any(code in str(refused) for code in ("409", "422")) else str(refused)

    with ThreadPoolExecutor(times) as pool:
        return sorted(pool.map(send, range(times)))


def test_simultaneous_approvals_and_transfers_happen_once(site):
    org, golfer = Person("Uma"), Person("Vik")
    trip, _ = make_trip([org, golfer])
    did = org.post(f"/trips/{trip}/decisions", {"title": "Where?", "method": "single", "deadline": future(3), "time_zone": "UTC"})["id"]
    for title in ("North", "South"):
        org.post(f"/trips/{trip}/decision-options", {"decision_id": did, "title": title, "kind": "destination", "source_name": "Quote"})
    org.post(f"/decisions/{did}:open")
    sid = golfer.post(f"/decisions/{did}/suggestions", {"title": "West", "kind": "destination", "source_name": "Friend"})["id"]
    approve = {"late_action": "reopen", "new_deadline": future(6)}
    assert together(lambda: org.post(f"/option-suggestions/{sid}:approve", approve)) == ["done"] + ["refused"] * 5
    assert [o["title"] for o in org.get(f"/decisions/{did}")["options"]].count("West") == 1

    cost = org.post(f"/trips/{trip}/cost-commitments", {"vendor": "Lodge", "description": "Rooms", "category": "lodging", "amount": "200.00",
                                                        "deposit_amount": "80.00", "deposit_due": future(5)[:10],
                                                        "balance_due": future(40)[:10], "recipient_user_id": org.id})["id"]
    org.post(f"/commitments/{cost}:allocate", {"method": "equal", "dry_run": False})
    deposit, balance = golfer.get(f"/trips/{trip}/finance/me")["obligations"]
    paid = golfer.post(f"/obligations/{deposit['id']}/payment-records", {
        "idempotency_key": "7d3c5b21-bbbb-4ccc-9ddd-234567890abc", "amount": "40.00",
        "paid_on": datetime.now().date().isoformat(), "method_label": "Cash"})
    org.post(f"/payment-records/{paid['id']}:confirm", {"action": "confirm"})
    org.post(f"/obligations/{deposit['id']}/adjustments", {"kind": "waiver", "amount": "10.00", "reason": "Goodwill"})
    move = {"target_obligation_id": balance["id"], "amount": "10.00", "reason": "Agreed"}
    assert together(lambda: org.post(f"/obligations/{deposit['id']}/credit-transfers", move)) == ["done"] + ["refused"] * 5
    after = golfer.get(f"/trips/{trip}/finance/me")["obligations"]
    assert [o["balance"] for o in after] == ["0.00", "50.00"]


def test_only_the_organizer_is_offered_the_button_that_closes_the_trip(site, chrome):
    org, finance = Person("Ola"), Person("Fin")
    trip, parts = make_trip([org, finance])
    org.call("PATCH", f"/trips/{trip}/participants/{parts['Fin']}/role", {"role": "financial_coordinator"})
    org.call("PATCH", f"/trips/{trip}", {"destination": "Pinehurst, North Carolina"})
    for status in ("confirmed", "in_progress", "completed"):
        org.call("PATCH", f"/trips/{trip}/status", {"status": status})
    for person, offered in ((finance, 0), (org, 1)):
        with person.browser(chrome) as page:
            page.goto(f"{SITE}/trips/{trip}/money")
            page.get_by_role("button", name="Check the numbers").click()
            expect(page.get_by_text("Everything agrees within the allowed difference.")).to_be_visible()
            expect(page.get_by_role("button", name="Close the trip")).to_have_count(offered)
    finance.post(f"/trips/{trip}:reconcile-financials", {"close": True}, expect_status=403)
