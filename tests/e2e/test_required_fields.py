"""Whatever the server insists on, the form must ask for.

Each of these once ended in "Give a reason" (or similar) with no field to type it into.
"""

import re

from playwright.sync_api import expect

from conftest import SITE, Person, make_trip
from test_money import cost, dialog


def test_setting_another_golfers_handicap_asks_for_a_reason(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, people = make_trip([ann, bo])
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play")
        page.get_by_role("button", name="Set another").click()
        d = dialog(page)
        d.get_by_label("Golfer").select_option(label="Bo Tester")
        reason = d.get_by_label("Reason", exact=True)
        expect(reason).to_be_visible()
        d.get_by_label("Handicap index").fill("12.4")
        d.get_by_label("Source").fill("Club card")
        for refused in ("", "       ", "ok"):  # empty, spaces only, too short: the popup stays open
            reason.fill(refused)
            d.get_by_role("button", name="Save handicap").click()
            expect(d).to_be_visible()
        assert bo.get(f"/trips/{trip}/handicaps") == []
        reason.fill("Card shown at check-in")
        d.get_by_role("button", name="Save handicap").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        section = page.locator("section", has=page.get_by_role("heading", name="Handicaps"))
        expect(section).to_contain_text("Bo Tester")
        expect(section).to_contain_text("12.4")
        expect(section).to_contain_text("Card shown at check-in")

        # A later correction adds a snapshot; the earlier one stays.
        page.get_by_role("button", name="Set another").click()
        d.get_by_label("Golfer").select_option(label="Bo Tester")
        d.get_by_label("Type").select_option(label="Adjusted by the organizer")
        d.get_by_label("Handicap index").fill("10.0")
        d.get_by_label("Source").fill("Committee")
        d.get_by_label("Reason for the adjustment").fill("Recent rounds")
        d.get_by_role("button", name="Save handicap").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
        expect(section).to_contain_text("Recent rounds")
        page.reload()
        expect(section).to_contain_text("10.0")

        # Your own, entered from this popup, needs no reason unless it is an adjustment.
        page.get_by_role("button", name="Set another").click()
        d.get_by_label("Golfer").select_option(label="Ann Tester")
        expect(d.get_by_label("Reason", exact=True)).to_have_count(0)
        d.get_by_label("Type").select_option(label="Adjusted by the organizer")
        expect(d.get_by_label("Reason for the adjustment")).to_be_visible()
    assert sorted(h["adjustment_reason"] for h in bo.get(f"/trips/{trip}/handicaps")) == ["Card shown at check-in", "Recent rounds"]
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play")
        expect(page.get_by_role("button", name="Set mine")).to_be_visible()
        expect(page.get_by_role("button", name="Set another")).to_have_count(0)


def test_approving_an_unchanged_split_again_asks_for_a_reason(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    cost(ann, trip)
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        page.get_by_role("button", name=re.compile("Change split")).click()
        d = dialog(page)
        d.get_by_role("button", name="Preview the split").click()
        d.get_by_label("Reason").fill("Confirmed with the group")
        d.get_by_role("button", name="Approve this split").click()
        expect(page.get_by_role("dialog")).to_have_count(0)
