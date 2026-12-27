"""Vote summary and editing, late options, people filters, removal and trip setup, through the interface."""

import re
from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import expect

from conftest import SITE, Person, make_trip


@pytest.fixture(scope="module")
def world(site):
    ann, bo, cy = Person("Ann"), Person("Bo"), Person("Cy")
    trip, parts = make_trip([ann, bo, cy])
    return ann, bo, cy, trip, parts


def decision(org, trip, method, options=("North", "South"), opened=True):
    deadline = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    did = org.post(f"/trips/{trip}/decisions", {"title": f"Summary {method}", "category": "destination", "method": method,
                                                "deadline": deadline, "time_zone": "America/New_York"})["id"]
    for title in options:
        org.post(f"/trips/{trip}/decision-options", {"decision_id": did, "title": title, "kind": "destination",
                                                     "source_name": "Quote", "price_amount": "900", "price_basis": "per_person"})
    if opened:
        org.post(f"/decisions/{did}:open")
    return did


@pytest.mark.parametrize("method", ["approval", "single", "ranked", "score", "availability"])
def test_a_saved_vote_is_read_only_until_edit_is_chosen(world, chrome, method):
    ann, bo, _, trip, _ = world
    did = decision(ann, trip, method)
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        summary = page.get_by_role("region", name="Your saved vote")
        submit = page.get_by_role("button", name="Submit my vote")

        def answer(first: bool):
            if method == "approval":
                page.get_by_role("checkbox", name="North" if first else "South").check()
            elif method == "single":
                page.get_by_role("radio", name="North" if first else "South").check()
            elif method == "ranked":
                if first:
                    page.get_by_role("button", name="North", exact=True).click()
                    page.get_by_role("button", name="South", exact=True).click()
                else:
                    page.get_by_role("button", name="Move South up").click()
            else:
                for name in ("North", "South"):
                    value = ("5" if first else "2") if method == "score" else ("Yes" if first else "Maybe")
                    page.get_by_role("group", name=name).get_by_text(value, exact=True).click()

        answer(True)
        page.get_by_label("Note", exact=True).fill("Kept note")
        submit.click()
        expect(page.get_by_text("Your vote has been successfully submitted.")).to_be_visible()
        expect(summary).to_contain_text("Kept note")
        expect(page.get_by_role("button", name=re.compile("Submit my vote|Update my vote"))).to_have_count(0)
        page.reload()
        expect(summary).to_be_visible()

        page.get_by_role("button", name="Edit my vote").click()
        expect(page.get_by_label("Note", exact=True)).to_have_value("Kept note")
        page.get_by_label("Note", exact=True).fill("Thrown away")
        page.get_by_role("button", name="Cancel").click()
        expect(summary).to_contain_text("Kept note")
        assert bo.get(f"/decisions/{did}")["my_response"]["revision"] == 1

        page.get_by_role("button", name="Edit my vote").click()
        answer(False)
        page.get_by_role("button", name="Update my vote").click()
        expect(page.get_by_text("Your vote has been successfully updated.")).to_be_visible()
        assert bo.get(f"/decisions/{did}")["my_response"]["revision"] == 2
        assert ann.get(f"/decisions/{did}")["participation"]["responded"] == 1

        ann.post(f"/decisions/{did}:close")
        page.reload()
        expect(summary).to_contain_text("Voting is closed")
        expect(page.get_by_role("button", name="Edit my vote")).to_have_count(0)


def test_opening_needs_two_options_and_a_bad_deadline_is_marked_in_place(world, chrome):
    ann, _, _, trip, _ = world
    did = decision(ann, trip, "ranked", options=("Only",), opened=False)
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        expect(page.get_by_role("button", name="Open voting")).to_be_disabled()
        expect(page.get_by_text("Add at least two options before opening the vote.")).to_be_visible()

        page.goto(f"{SITE}/trips/{trip}/decide")
        page.get_by_role("button", name="Start a decision").click()
        page.get_by_label("What are you deciding?").fill("Too late")
        page.get_by_label("Voting closes").fill("2020-01-01T10:00")
        page.get_by_role("button", name="Create and add options").click()
        expect(page.get_by_text("The closing time must be in the future.")).to_be_visible()
        expect(page.get_by_label("Voting closes")).to_be_focused()
        expect(page.get_by_label("What are you deciding?")).to_have_value("Too late")


def test_people_summary_filters_removal_and_history(world, chrome):
    ann, _, _, trip, _ = world
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/people")
        people = page.get_by_role("list", name="People on the trip")
        page.get_by_label("Search by name").fill("cy")
        expect(people.get_by_role("listitem").first).to_contain_text("Cy Tester")
        expect(page.get_by_text("Showing 1 of 3 people.")).to_be_visible()
        page.get_by_label("Reply").select_option("declined")
        expect(page.get_by_text("Nobody matches these filters")).to_be_visible()
        page.get_by_role("button", name="Clear filters").click()
        page.get_by_role("button", name="Change Cy Tester").click()
        page.get_by_role("button", name="Remove from trip").click()
        page.get_by_role("button", name="Yes, remove Cy Tester").click()
        expect(people).not_to_contain_text("Cy Tester")
        expect(page.get_by_role("list", name="Trip history entries")).to_contain_text("Participant removed: Cy Tester")
        page.get_by_role("button", name="Add people").click()
        add = page.get_by_role("dialog")
        add.get_by_role("checkbox", name="Cy Tester Removed from this trip earlier").check()
        add.get_by_role("button", name="Add 1 person").click()
        expect(people).to_contain_text("Cy Tester")


def test_adding_one_then_everyone_from_the_group(site, chrome):
    org, others = Person("Ola"), [Person(n) for n in ("Dee", "Eli", "Fay", "Gus")]
    group = org.post("/groups", {"name": "Bulk add club"})["id"]
    for p in others:
        org.post(f"/groups/{group}/members", {"user_id": p.id, "role": "player"})
    trip = org.post("/trips", {"group_id": group, "name": "Bulk add trip", "capacity": 12})["id"]
    org.call("PATCH", f"/trips/{trip}/status", {"status": "planning"})
    with org.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/people")
        people = page.get_by_role("list", name="People on the trip")
        dialog = page.get_by_role("dialog")
        card = lambda label: page.locator("div.card", has=page.get_by_text(label, exact=True)).locator("dd").first

        page.get_by_role("button", name="Add people").click()
        expect(dialog.get_by_role("button", name="Add selected")).to_be_disabled()
        dialog.get_by_role("checkbox", name="Dee Tester").check()
        dialog.get_by_role("button", name="Add 1 person").click()
        expect(page.get_by_text("Added to the trip: Dee Tester.")).to_be_visible()
        expect(people).to_contain_text(others[0].email)

        page.get_by_role("button", name="Add people").click()
        expect(dialog.get_by_role("list", name="Already on this trip")).to_contain_text("Dee Tester")
        expect(dialog.get_by_role("list", name="Available to add")).not_to_contain_text("Dee Tester")
        dialog.get_by_role("checkbox", name="Select all (3)").check()
        dialog.get_by_role("button", name="Add 3 people").click()
        expect(people.get_by_role("listitem").filter(has_text="Invited")).to_have_count(4)
        page.reload()
        expect(people).to_contain_text("Gus Tester")
        expect(card("People on the trip")).to_have_text("5")
        expect(card("Total capacity")).to_have_text("12")
        expect(card("Confirmed golfers")).to_have_text("1")  # the organizer
        expect(card("Available places")).to_have_text("11")

        page.get_by_role("button", name="Add people").click()
        expect(dialog.get_by_text("Everyone in the group is already on this trip.")).to_be_visible()

    dee = others[0]
    assert dee.get(f"/trips/{trip}/rsvp")["rsvp_status"] == "invited"
    with dee.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/people")
        people = page.get_by_role("list", name="People on the trip")
        expect(people).to_contain_text(dee.email)
        expect(people).not_to_contain_text(others[1].email)


def test_house_rules_are_read_until_edit_is_chosen(site, chrome):
    org, player = Person("Ida"), Person("Jon")
    group = org.post("/groups", {"name": "Rules club"})["id"]
    org.post(f"/groups/{group}/members", {"user_id": player.id, "role": "player"})
    rules = "1. Winner buys.\n2. Pairings rotate:\n   a) daily"
    # The offline worker would otherwise take requests out of reach of the simulated failure in some browsers.
    with org.browser(chrome, service_workers="block") as page:
        page.goto(f"{SITE}/groups/{group}")
        card = page.get_by_role("region", name="House rules")
        box = card.get_by_label("House rules text")
        expect(card.get_by_role("button", name="Save house rules")).to_be_disabled()
        box.fill(rules)
        card.get_by_role("button", name="Save house rules").click()
        expect(card.get_by_text("House rules saved.")).to_be_visible()
        expect(box).to_have_count(0)
        expect(card.locator("p.whitespace-pre-wrap")).to_have_text(rules, use_inner_text=True)

        page.reload()
        card.get_by_role("button", name="Edit house rules").click()
        expect(box).to_have_value(rules)
        box.fill("Thrown away")
        card.get_by_role("button", name="Cancel").click()
        expect(card).to_contain_text("Winner buys.")
        expect(card).not_to_contain_text("Thrown away")

        card.get_by_role("button", name="Edit house rules").click()
        box.fill(rules + "\n3. No mulligans.")
        page.route("**/house-rules", lambda route: route.fulfill(status=500, json={"detail": "The rules could not be saved."}))
        card.get_by_role("button", name="Update house rules").click()
        expect(card.get_by_role("alert")).to_contain_text("The rules could not be saved.")
        expect(box).to_have_value(rules + "\n3. No mulligans.")
        page.unroute("**/house-rules")
        card.get_by_role("button", name="Update house rules").click()
        expect(card.get_by_text("House rules updated.")).to_be_visible()
        expect(card).to_contain_text("No mulligans.")

    with player.browser(chrome) as page:
        page.goto(f"{SITE}/groups/{group}")
        card = page.get_by_role("region", name="House rules")
        expect(card).to_contain_text("No mulligans.")
        expect(card.get_by_role("button")).to_have_count(0)
        expect(card.get_by_role("textbox")).to_have_count(0)


def test_setup_proposals_reach_the_trip_home(world, chrome):
    ann = world[0]
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/create")
        page.get_by_label("Golf group").select_option(index=1)
        page.get_by_label("Trip name").fill("Proposal trip")
        page.get_by_label("Proposed budget per golfer (USD)").fill("1800")
        page.get_by_label("Trip character").fill("Competitive")
        page.get_by_label("Expected starting cities").fill("Hyderabad, Mumbai")
        page.get_by_role("button", name="Create Trip").click()
        page.wait_for_url(re.compile(r"/trips/[0-9a-f-]{36}$"))
        card = page.locator("section", has=page.get_by_role("heading", name="Trip assumptions"))
        expect(card).to_contain_text("$1,800.00")
        expect(card).to_contain_text("Hyderabad, Mumbai")
        expect(card).to_contain_text("Undecided")
