"""Commit and Pay: splits, disputes, corrections, adjustments and reminders through the interface."""

import re

import pytest
from playwright.sync_api import expect

from conftest import SITE, Person, day, make_trip, told


@pytest.fixture
def world(site):
    ann, bo, cy = Person("Ann"), Person("Bo"), Person("Cy")
    trip, parts = make_trip([ann, bo, cy])
    return ann, bo, cy, trip, parts


def cost(org, trip, amount="300.00", split=True, **extra):
    cid = org.post(f"/trips/{trip}/cost-commitments", {"vendor": "Lodge", "description": "Cabin", "category": "lodging", "amount": amount, "balance_due": day(60), **extra})["id"]
    if split:
        effect = org.post(f"/commitments/{cid}:allocate", {"method": "equal"})
        org.post(f"/commitments/{cid}:allocate", {"method": "equal", "dry_run": False, "effect_id": effect["effect_id"]})
    return cid


def owed(org, trip):
    return {p["name"].split()[0]: p["owed"] for p in org.get(f"/trips/{trip}/finance")["people"]}


def dialog(page):
    return page.get_by_role("dialog")


def closed(page):
    expect(dialog(page)).to_have_count(0)


def test_exact_and_share_splits_need_a_fresh_preview_and_a_reason(world, chrome):
    ann, _, _, trip, _ = world
    cost(ann, trip, "100.00")
    assert sorted(owed(ann, trip).values()) == ["33.33", "33.33", "33.34"]
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        page.get_by_role("button", name="Change split Cabin").click()
        d = dialog(page)
        d.get_by_label("Split", exact=True).select_option("exact")
        for name, value in (("Ann", "50"), ("Bo", "30"), ("Cy", "10")):
            d.get_by_label(f"Exact for {name} Tester").fill(value)
        d.get_by_role("button", name="Preview the split").click()
        expect(d.get_by_role("alert")).to_be_visible()  # 90 of 100
        d.get_by_label("Exact for Cy Tester").fill("20")
        d.get_by_role("button", name="Preview the split").click()
        expect(d.get_by_text("This changes what people already owe.")).to_be_visible()
        d.get_by_label("Exact for Cy Tester").fill("25")
        expect(d.get_by_role("button", name="Approve this split")).to_have_count(0)  # editing discards the preview
        d.get_by_label("Exact for Cy Tester").fill("20")
        d.get_by_role("button", name="Preview the split").click()
        d.get_by_label("Reason").fill("Ann takes the big room")
        d.get_by_role("button", name="Approve this split").click()
        closed(page)
    assert owed(ann, trip) == {"Ann": "50.00", "Bo": "30.00", "Cy": "20.00"}


def test_dispute_resolution_and_correction(world, chrome):
    ann, bo, _, trip, _ = world
    cost(ann, trip)
    with bo.browser(chrome) as phone, ann.browser(chrome) as page:
        phone.goto(f"{SITE}/trips/{trip}/money")
        phone.get_by_role("button", name=re.compile("Record a payment for Cabin")).click()
        dialog(phone).get_by_label("How it was paid").fill("Check")
        dialog(phone).get_by_label("Reference").fill("4242 4242 4242 4242")
        dialog(phone).get_by_role("button", name="Record payment").click()
        expect(dialog(phone).get_by_text("Never enter a card or account number")).to_be_visible()
        dialog(phone).get_by_label("Reference").fill("Check 118")
        dialog(phone).get_by_label("Proof or note").fill("Handed over at the clubhouse")
        dialog(phone).get_by_role("button", name="Record payment").click()
        closed(phone)
        page.goto(f"{SITE}/trips/{trip}/money")
        page.get_by_role("button", name="View proof").click()
        expect(page.get_by_text("Handed over at the clubhouse")).to_be_visible()
        page.get_by_role("button", name="It did not arrive").click()
        dialog(page).get_by_label("Explain why").fill("Nothing has reached the lodge")
        dialog(page).get_by_role("button", name="Send").click()
        closed(page)
        phone.reload()
        phone.get_by_role("button", name="Dispute").click()
        dialog(phone).get_by_label("Explain why").fill("The check was cashed on Monday")
        dialog(phone).get_by_role("button", name="Send").click()
        closed(phone)
        page.reload()
        expect(page.get_by_text("Nothing has reached the lodge")).to_be_visible()  # both statements are kept
        expect(page.get_by_text("The check was cashed on Monday")).to_be_visible()
        page.get_by_role("button", name="Settle").click()
        dialog(page).get_by_label("Reason").fill("The lodge found the check")
        dialog(page).get_by_role("button", name="Settle").click()
        closed(page)
    assert {p["name"].split()[0]: p["paid"] for p in ann.get(f"/trips/{trip}/finance")["people"]}["Bo"] == "100.00"


def test_adjustments_exemptions_price_changes_and_reminders(world, chrome):
    ann, bo, cy, trip, parts = world
    cost(ann, trip, balance_due=day(-2))
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        expect(page.get_by_text("3 golfers overdue")).to_be_visible()
        row = page.get_by_role("listitem").filter(has=page.locator("summary", has_text="Bo Tester"))
        row.locator("summary").click()
        row.get_by_role("button", name="Adjust").click()
        dialog(page).get_by_label("Amount in US dollars").fill("40")
        dialog(page).get_by_label("Reason").fill("Bo is driving everyone")
        dialog(page).get_by_role("button", name="Save adjustment").click()
        closed(page)
        assert owed(ann, trip)["Bo"] == "60.00"
        page.get_by_role("button", name="Change amount").click()
        dialog(page).get_by_label("Amount in US dollars").fill("30")
        dialog(page).get_by_label("Reason").fill("The lodge added a cleaning fee")
        dialog(page).get_by_role("button", name="Save").click()
        closed(page)
        assert owed(ann, trip)["Cy"] == "100.00"  # nothing moves until the change is approved
        expect(page.get_by_role("heading", name="Changes to review")).to_be_visible()
        page.get_by_label("Reason golfers will see").fill("Cleaning fee shared equally")
        page.get_by_role("button", name="Approve this change").click()
        expect(page.get_by_role("heading", name="Changes to review")).to_have_count(0)
        assert owed(ann, trip) == {"Ann": "110.00", "Bo": "70.00", "Cy": "110.00"}
        page.get_by_role("button", name="Send reminders").click()
        dialog(page).get_by_role("button", name="Send reminders").click()
        expect(dialog(page).get_by_text(re.compile(r"\d reminders? sent"))).to_be_visible()
        page.keyboard.press("Escape")
        with page.expect_download() as file:
            page.get_by_role("button", name="Export records").click()
        assert "Bo Tester: Cabin (balance) still owed,70.00" in open(file.value.path(), encoding="utf-8-sig").read()
    told(cy, "overdue since")


def test_one_payment_can_cover_part_of_several_items(world, chrome):
    ann, bo, _, trip, _ = world
    cost(ann, trip, "300.00", deposit_amount="90.00", deposit_due=day(5), balance_due=day(9))
    other = ann.post(f"/trips/{trip}/cost-commitments", {"vendor": "Golf club", "description": "Tee times", "category": "golf", "amount": "60.00", "balance_due": day(60)})["id"]
    effect = ann.post(f"/commitments/{other}:allocate", {"method": "equal"})
    ann.post(f"/commitments/{other}:allocate", {"method": "equal", "dry_run": False, "effect_id": effect["effect_id"]})
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        page.get_by_role("button", name="Record a payment for Cabin, deposit").click()
        d = dialog(page)
        d.get_by_label("Cabin, balance").check()
        expect(d.get_by_label("Tee times, balance")).to_have_count(0)  # paid to someone else, so it needs its own payment
        d.get_by_label("Amount for Cabin, balance").fill("20.10")
        expect(d.get_by_text("$50.10")).to_be_visible()
        d.get_by_label("How it was paid").fill("Zelle")
        d.get_by_role("button", name="Record payment").click()
        closed(page)
    mine = bo.get(f"/trips/{trip}/finance/me")
    assert len(mine["payments"]) == 1 and mine["payments"][0]["amount"] == "50.10"
    assert sorted(a["amount"] for a in mine["payments"][0]["allocations"]) == ["20.10", "30.00"]
    assert mine["totals"]["paid"] == "0.00"  # nothing counts until the recipient confirms
    ann.post(f"/payment-records/{mine['payments'][0]['id']}:confirm", {"action": "confirm"})
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        expect(page.get_by_text("Partially paid")).to_be_visible()
        with page.expect_download() as file:
            page.get_by_role("button", name="My statement").click()
        text = open(file.value.path(), encoding="utf-8-sig").read()
    assert "50.10" in text and "Bo Tester" in text and "Ann Tester,Cabin" not in text and "Cy Tester" not in text


def test_a_golfer_without_a_share_is_flagged_until_an_exemption_is_approved(world, chrome):
    ann, _, cy, trip, parts = world
    cid = cost(ann, trip, split=False)
    body = {"method": "selected", "participant_ids": [parts["Ann"], parts["Bo"]]}
    effect = ann.post(f"/commitments/{cid}:allocate", body)
    ann.post(f"/commitments/{cid}:allocate", {**body, "dry_run": False, "effect_id": effect["effect_id"]})
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        expect(page.get_by_text("Confirmed without a share")).to_be_visible()
        page.locator("summary", has_text="Cy Tester").click()
        page.get_by_role("button", name="Approve no share of costs").click()
        dialog(page).get_by_label("Reason").fill("Cy is our guest of honor")
        dialog(page).get_by_role("button", name="Save").click()
        closed(page)
        expect(page.get_by_text("Confirmed without a share")).to_have_count(0)
    with cy.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        expect(page.get_by_text("You have no share of the costs")).to_be_visible()
        expect(page.get_by_text(re.compile("Cy is our guest of honor"))).to_be_visible()


def test_unpaid_deposits_show_the_booking_at_risk_and_the_exposed_amount(world, chrome):
    ann, bo, _, trip, _ = world
    cost(ann, trip, deposit_amount="90.00", deposit_due=day(-1), balance_due=day(9))
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/money")
        expect(page.get_by_text("At risk")).to_be_visible()
        expect(page.get_by_text("Deposit not yet confirmed from Ann Tester, Bo Tester, Cy Tester.")).to_be_visible()
        expect(page.get_by_text("3 golfers overdue")).to_be_visible()
        f = ann.get(f"/trips/{trip}/finance")["totals"]
        assert (f["overdue"], f["exposed"]) == ("90.00", "300.00")
        for label, value in (("Overdue", "$90.00"), ("Exposed", "$300.00")):
            expect(page.locator("dl div", has=page.locator("dt", has_text=re.compile(f"^{label}$"))).first).to_contain_text(value)
