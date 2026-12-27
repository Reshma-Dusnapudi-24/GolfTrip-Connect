"""Decide: every ballot type, private notes, limits, late options and preferences, through the interface."""

import re
from datetime import datetime, timedelta, timezone

import pytest
from playwright.sync_api import expect

from conftest import SITE, Person, make_trip, told


@pytest.fixture(scope="module")
def world(site):
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    return ann, bo, trip


def decision(org, trip, method, **extra):
    deadline = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    did = org.post(f"/trips/{trip}/decisions", {"title": f"By {method}", "category": "destination", "method": method, "deadline": deadline,
                                                "time_zone": "America/New_York", **extra})["id"]
    for title, price in (("North", "900"), ("South", "1100")):
        org.post(f"/trips/{trip}/decision-options", {"decision_id": did, "title": title, "kind": "destination", "source_name": "Quote",
                                                    "price_amount": price, "price_basis": "per_person"})
    org.post(f"/decisions/{did}:open")
    return did


def submit(page):
    page.get_by_role("button", name=re.compile("my vote")).click()
    expect(page.get_by_text(re.compile("Your vote has been successfully (submitted|updated)."))).to_be_visible()


def test_single_ranked_score_and_availability_ballots(world, chrome):
    ann, bo, trip = world
    with bo.browser(chrome) as page:
        def go(method, **extra):
            did = decision(ann, trip, method, **extra)
            page.goto(f"{SITE}/trips/{trip}/decide/{did}")
            expect(page.get_by_text("Your vote", exact=True)).to_be_visible()
            return did

        def ballot(did):
            options = {o["id"]: o["title"] for o in bo.get(f"/decisions/{did}")["options"]}
            return {options[k]: v for k, v in bo.get(f"/decisions/{did}")["my_response"]["ballot"].items()}
        did = go("single")
        page.get_by_role("radio", name="South").check()
        submit(page)
        assert ballot(did) == {"North": False, "South": True}
        did = go("ranked")
        page.get_by_role("button", name="North", exact=True).click()
        page.get_by_role("button", name="South", exact=True).click()
        page.get_by_role("button", name="Move South up").click()
        submit(page)
        assert ballot(did) == {"South": 1, "North": 2}
        did = go("score", score_max=5)
        page.get_by_role("group", name="North").get_by_text("5", exact=True).click()
        expect(page.get_by_role("button", name="Submit my vote")).to_be_disabled()  # every option needs a score
        page.get_by_role("group", name="South").get_by_text("2", exact=True).click()
        submit(page)
        assert ballot(did) == {"North": 5, "South": 2}
        did = go("availability")
        page.get_by_role("group", name="North").get_by_text("Yes").click()
        page.get_by_role("group", name="South").get_by_text("Maybe").click()
        submit(page)
        assert ballot(did) == {"North": "yes", "South": "maybe"}


def test_private_notes_limits_and_conditions(world, chrome):
    ann, bo, trip = world
    did = decision(ann, trip, "approval")
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_role("checkbox", name="North").check()
        page.get_by_text("Limits and conditions").click()
        page.get_by_role("button", name="Add a limit").click()
        page.get_by_label("Limit", exact=True).select_option("mobility")
        page.get_by_label("Detail").fill("I need a cart")
        page.get_by_role("button", name="Add a condition").click()
        page.get_by_label("I would accept").select_option(label="South")
        page.get_by_label("Only if").fill("we share rooms")
        page.get_by_label("Note", exact=True).fill("Please keep this between us")
        page.get_by_label("Only organizers can read this note").check()
        submit(page)
        # Revising keeps what was entered
        page.reload()
        expect(page.get_by_role("region", name="Your saved vote")).to_contain_text("I need a cart")
        page.get_by_role("button", name="Edit my vote").click()
        expect(page.get_by_label("Detail")).to_have_value("I need a cart")
        page.get_by_role("checkbox", name="South").check()
        submit(page)
    assert len(bo.get(f"/decisions/{did}/my-history")) == 2
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        expect(page.get_by_text("Please keep this between us")).to_be_visible()
        expect(page.get_by_text("accepts South if we share rooms")).to_be_visible()
        page.get_by_role("button", name="Mark as worked out").click()
        page.get_by_role("dialog").get_by_label("Resolution").fill("Carts are included for everyone")
        page.get_by_role("dialog").get_by_role("button", name="Save").click()
        expect(page.get_by_text("Worked out: Carts are included for everyone")).to_be_visible()


def test_a_late_option_reopens_the_vote_and_the_organizer_can_overrule(world, chrome):
    ann, bo, trip = world
    did = decision(ann, trip, "approval")
    seen = bo.get(f"/decisions/{did}")
    bo.post(f"/decisions/{did}/votes", {"options_version": seen["options_version"], "ballot": {o["id"]: o["title"] == "North" for o in seen["options"]}, "reasons": []})
    with ann.browser(chrome) as page, bo.browser(chrome) as phone:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_role("button", name="Add an option").click()
        d = page.get_by_role("dialog")
        d.get_by_label("Name", exact=True).fill("East")
        d.get_by_label("Where this came from").fill("Late quote")
        d.get_by_label("Price is", exact=True).select_option("unknown")
        d.get_by_label("Because of this change").select_option("reopen")
        d.get_by_label("New deadline").fill((datetime.now() + timedelta(days=3)).strftime("%Y-%m-%dT%H:%M"))
        d.get_by_label("Explain to the group").fill("A better offer arrived today")
        d.get_by_role("button", name="Add option").click()
        expect(page.get_by_role("heading", name="East")).to_be_visible()
        phone.goto(f"{SITE}/trips/{trip}/decide/{did}")
        expect(phone.get_by_text("The options changed")).to_be_visible()
        expect(phone.get_by_text("Price unknown").first).to_be_visible()
        phone.get_by_role("button", name="Review my vote").click()
        submit(phone)
        page.get_by_role("button", name="Close voting").click()
        page.get_by_role("button", name="Make the decision").click()
        d = page.get_by_role("dialog")
        d.get_by_label("Outcome").select_option(label="South")
        expect(d.get_by_text("The group's vote did not favor this.")).to_be_visible()
        d.get_by_label("Why this option?").fill("North sold out this morning.")
        d.get_by_label("Why not wait?").fill("Rooms are held until tonight.")
        d.get_by_role("button", name="Finalize decision").click()
        expect(page.get_by_text("This differs from the vote result.")).to_be_visible()


def test_mock_golftrip_packages_are_labelled_and_join_the_vote(world, chrome):
    ann, _, trip = world
    deadline = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    did = ann.post(f"/trips/{trip}/decisions", {"title": "Package", "category": "package", "method": "approval", "deadline": deadline, "time_zone": "UTC"})["id"]
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_role("button", name="Golf Packages").click()
        expect(page.get_by_text("None can be booked.")).to_be_visible()
        page.get_by_role("button", name="Add to this vote").first.click()
        expect(page.get_by_role("dialog")).to_have_count(0)
    assert len(ann.get(f"/decisions/{did}")["options"]) == 1


def test_reasons_can_be_filtered_and_small_groups_stay_anonymous(world, chrome):
    ann, bo, trip = world
    did = decision(ann, trip, "approval", reveal="live")
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_role("checkbox", name="North").check()
        page.get_by_role("checkbox", name="Price").check()
        page.get_by_role("checkbox", name="Dining").check()
        page.get_by_label("Price is about").select_option(label="North")
        submit(page)
        reasons = page.get_by_role("list", name="Reasons")
        expect(reasons.get_by_role("listitem")).to_have_count(2)
        page.get_by_label("About", exact=True).select_option(label="North")
        expect(reasons.get_by_role("listitem")).to_have_text(["Price 1"])
        page.get_by_label("From", exact=True).select_option(label="Players")
        expect(page.get_by_text("Too few people to show")).to_be_visible()
        page.reload()
        page.get_by_role("button", name="Edit my vote").click()
        expect(page.get_by_label("Price is about")).to_have_value(next(o["id"] for o in bo.get(f"/decisions/{did}")["options"] if o["title"] == "North"))
    with ann.browser(chrome) as page:  # organizers may read private notes, so they see small groups too
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        page.get_by_label("From", exact=True).select_option(label="Players")
        expect(page.get_by_role("list", name="Reasons").get_by_role("listitem")).to_have_count(2)


def test_reminders_and_a_new_deadline_reach_the_group(world, chrome):
    ann, bo, trip = world
    did = decision(ann, trip, "approval")
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        expect(page.get_by_text("Waiting for:").locator("..")).to_contain_text("Bo Tester")
        with page.expect_response(lambda r: r.url.endswith(":remind") and r.ok):
            page.get_by_role("button", name="Remind those who have not voted").click()
        before = ann.get(f"/decisions/{did}")["deadline"]
        page.get_by_role("button", name="Change deadline").click()
        d = page.get_by_role("dialog")
        d.get_by_label("New deadline").fill((datetime.now() + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M"))
        d.get_by_label("Tell the group why").fill("Two of us are travelling")
        d.get_by_role("button", name="Save and notify the group").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
    assert ann.get(f"/decisions/{did}")["deadline"] > before
    told(bo, "Your vote is needed")
    told(bo, "Two of us are travelling")


def test_saved_preferences_are_suggested_unless_paused(world, chrome):
    ann, bo, trip = world
    did = decision(ann, trip, "approval")
    bo.call("PUT", "/preferences/me", {"consent": True, "share_with_golftrip": False, "items": [
        {"key": "dining", "value": "No shellfish", "suppressed": False}, {"key": "room", "value": "Ground floor", "suppressed": False}]})
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/preferences")
        page.get_by_label("Pause this preference").first.check()
        page.get_by_role("button", name="Save preferences").click()
        expect(page.get_by_text("Saved.")).to_be_visible()
        assert [i["suppressed"] for i in bo.get("/preferences/me")["items"]] == [True, False]
        page.goto(f"{SITE}/trips/{trip}/decide/{did}")
        saved = page.get_by_role("group", name="Your saved preferences")
        expect(saved.get_by_role("button")).to_have_text(["Room: Ground floor"])
        saved.get_by_role("button").click()
        expect(page.get_by_label("Note", exact=True)).to_have_value("Room: Ground floor")
        page.goto(f"{SITE}/trips/{trip}/plan")
        page.get_by_role("group", name="Your saved preferences").get_by_role("button").click()
        page.get_by_role("button", name="Save my travel").click()
        expect(page.get_by_text("Travel details saved.")).to_be_visible()
    assert bo.get(f"/trips/{trip}/travel/me")["room_request"] == "Room: Ground floor"


def test_preferences_are_saved_with_consent_and_can_be_deleted(site, chrome):
    cy = Person("Cy")
    with cy.browser(chrome) as page:
        page.goto(f"{SITE}/preferences")
        page.wait_for_load_state("networkidle")
        page.get_by_label("Remember my preferences between trips").check()
        page.get_by_role("button", name="Add a preference").click()
        page.get_by_label("Preference", exact=True).fill("RDU")
        page.get_by_role("button", name="Save preferences").click()
        expect(page.get_by_text("Saved.")).to_be_visible()
        assert [(i["key"], i["value"]) for i in cy.get("/preferences/me")["items"]] == [("home_airport", "RDU")]
        page.get_by_role("button", name="Delete my preferences").click()
        expect(page.get_by_text("Your preferences were deleted.")).to_be_visible()
        assert cy.get("/preferences/me")["items"] == []
