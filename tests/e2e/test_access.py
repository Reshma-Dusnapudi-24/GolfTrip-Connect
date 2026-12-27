"""Who can see what, checked in the browser and against the API with real sessions."""

import json

import pytest
from playwright.sync_api import expect

from conftest import SITE, Person


@pytest.fixture(scope="module")
def cast(demo):
    people = {n: Person(n, f"demo.{n}@example.com", demo) for n in ("olivia", "priya", "jo", "gale", "spencer")}
    trips = people["olivia"].get("/trips?limit=100")["items"]
    people["trip"] = next(t["id"] for t in trips if t["name"] == "Demo: Lake Weekend")
    people["outsider"] = Person("Outsider")
    return people


def test_a_spectator_sees_only_the_leaderboard(cast, chrome):
    trip = cast["trip"]
    with cast["spencer"].browser(chrome) as page:
        page.get_by_role("link", name="Demo: Lake Weekend").click()
        expect(page.get_by_role("heading", name="Leaderboard")).to_be_visible()
        expect(page.get_by_text("Player 1", exact=True).first).to_be_visible()
        assert page.get_by_role("navigation", name="Trip").get_by_role("link").all_inner_texts() == ["Play"]
        body = page.locator("body").inner_text()
        assert "Whitfield" not in body and "Sam" not in body and "Olivia" not in body and "Lake Marlowe" not in body and "$" not in body
        for tab in ("money", "plan", "decide", "people", "memories"):
            page.goto(f"{SITE}/trips/{trip}/{tab}")
            expect(page.get_by_text("Trip unavailable or access denied").first).to_be_visible()


@pytest.mark.parametrize("path", ["", "/roster", "/itinerary", "/resources", "/travel", "/finance", "/finance/me", "/decisions", "/archive",
                                  "/media", "/audit", "/handicaps", "/actions/group", "/golftrip-offers"])
def test_guests_spectators_and_outsiders_are_refused(cast, path):
    trip = cast["trip"]
    for who in ("spencer", "outsider") + (("gale",) if path not in ("", "/roster") else ()):
        cast[who].get(f"/trips/{trip}{path}", expect_status=403)


def test_a_golfer_sees_only_their_own_money(cast, chrome):
    trip = cast["trip"]
    cast["jo"].get(f"/trips/{trip}/finance", expect_status=403)
    with cast["jo"].browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        expect(page.get_by_role("heading", name="What I owe")).to_be_visible()
        assert "Hannah" not in page.locator("main").inner_text()
        assert page.get_by_role("button", name="Add a cost").count() == 0


def test_a_golfer_has_no_edit_controls_and_cannot_edit_by_url(cast, chrome):
    """The original Edit Trip defect: players could open and submit the edit form."""
    trip = next(t["id"] for t in cast["olivia"].get("/trips?limit=100")["items"] if t["name"] == "Demo: Spring 2027")
    cast["jo"].call("PATCH", f"/trips/{trip}", {"name": "Hijacked"}, expect_status=403)
    with cast["jo"].browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}")
        expect(page.get_by_role("heading", name="Who is coming")).to_be_visible()
        assert page.get_by_role("link", name="Edit details").count() == 0
        page.goto(f"{SITE}/trips/{trip}/edit")
        page.wait_for_load_state("networkidle")
        assert page.get_by_role("button", name="Save").count() == 0
    with cast["olivia"].browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}")
        expect(page.get_by_role("link", name="Edit details")).to_be_visible()


def test_the_session_is_out_of_reach_of_scripts_and_ends_on_sign_out(cast, chrome):
    with cast["jo"].browser(chrome) as page:
        stored = page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, document.cookie])")
        assert json.loads(stored) == [{}, {}, ""]
        cookie = next(c for c in page.context.cookies() if "session" in c["name"].lower() or "refresh" in c["name"].lower())
        assert cookie["httpOnly"] and cookie["sameSite"] == "Strict"
        page.reload()
        expect(page.get_by_role("heading", name="Hello, Jo")).to_be_visible()  # restored from the cookie
        page.get_by_role("button", name="Jo account menu").click()
        page.get_by_role("button", name="Sign out").click()
        page.wait_for_url("**/login")
        page.goto(f"{SITE}/dashboard")
        page.wait_for_url("**/login")


def test_user_text_is_never_run_as_code(cast, chrome):
    p = Person("Xss")
    p.post("/groups", {"name": "Markup club", "description": "<img src=x onerror=window.pwned=1><script>window.pwned=1</script>"})
    with p.browser(chrome) as page:
        page.goto(f"{SITE}/groups")
        expect(page.get_by_text("<img src=x onerror=window.pwned=1>").first).to_be_visible()  # shown as text
        assert page.evaluate("window.pwned") is None


def test_home_shows_countdown_amount_due_todays_plan_and_open_decisions(cast, chrome):
    with cast["jo"].browser(chrome) as page:
        home = page.get_by_role("region", name="At a glance: Demo: Lake Weekend")
        # Which golfer gets the odd cent of a split depends on random ids, so take the figure from the ledger.
        due = min((o for o in cast["jo"].get(f"/trips/{cast['trip']}/finance/me")["obligations"]
                   if float(o["balance"]) > 0 and o["due_date"]), key=lambda o: o["due_date"])
        for text in ("Under way", f"${float(due['balance']):,.2f}", "Saturday round", "None open"):
            expect(home).to_contain_text(text)


def test_settings_operations_and_the_new_sections_work(cast, chrome, demo):
    trip = cast["trip"]
    group = cast["olivia"].get(f"/trips/{trip}")["group_id"]
    with cast["olivia"].browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}")
        expect(page.get_by_role("heading", name="Trip assumptions")).to_be_visible()
        change = page.get_by_role("button", name="Change starting city")
        expect(change.or_(page.get_by_label("Where I will travel from"))).to_be_visible()
        if change.count():  # a saved city is shown to read, and opened only to change it
            change.click()
        page.get_by_label("Where I will travel from").fill("Durham")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.get_by_text("Starting point saved.")).to_be_visible()
        page.goto(f"{SITE}/trips/{trip}/plan")
        expect(page.get_by_role("link", name="Lodge arrival instructions")).to_be_visible()
        page.goto(f"{SITE}/settings")
        expect(page.get_by_text("Proof of concept")).to_be_visible()
        page.get_by_label("Golf", exact=True).uncheck()
        page.get_by_role("button", name="Save notification settings").click()
        expect(page.get_by_text("Settings saved.")).to_be_visible()
        page.goto(f"{SITE}/groups/{group}")
        expect(page.get_by_role("heading", name="Trips and traditions")).to_be_visible()
        expect(page.get_by_label("House rules")).to_contain_text("Winner buys")
    support = Person("Sofia", "demo.sofia@example.com", demo)
    with support.browser(chrome) as page:
        page.goto(f"{SITE}/operations")
        expect(page.get_by_role("heading", name="Health")).to_be_visible()
        retry = page.get_by_role("button", name="Retry")
        if retry.count():
            retry.first.click()
            page.get_by_role("dialog").get_by_label("Reason").fill("Mail service was restarted")
            page.get_by_role("dialog").get_by_role("button", name="Queue it again").click()
            expect(page.get_by_role("dialog")).to_have_count(0)
        expect(page.get_by_role("main")).to_contain_text("Mail service was restarted")
