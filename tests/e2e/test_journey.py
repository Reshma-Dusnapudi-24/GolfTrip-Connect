"""Decide, Commit and Pay, Play, Close and Remember: one new trip, start to finish, in real browsers."""

import re
from datetime import datetime, timedelta

from playwright.sync_api import expect

from conftest import PASSWORD, PARS, SITE, Person, day, mail_to
from uuid import uuid4


def tab(page, name):
    page.get_by_role("navigation", name="Trip").get_by_role("link", name=name).click()


def dialog(page):
    return page.get_by_role("dialog")


def closed(page):
    expect(page.get_by_role("dialog")).to_have_count(0, timeout=10000)


def register(page, first):
    email = f"{first.lower()}.{uuid4().hex[:10]}@example.com"
    page.goto(f"{SITE}/register")
    for label, value in (("First name", first), ("Last name", "Journey"), ("Email address", email), ("Password", PASSWORD), ("Confirm password", PASSWORD)):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button", name=re.compile("create account", re.I)).click()
    page.wait_for_url(re.compile("login|dashboard"))
    return email


def add_option(page, name, price):
    page.get_by_role("button", name="Add an option").click()
    d = dialog(page)
    d.get_by_label("Name", exact=True).fill(name)
    d.get_by_label("Where this came from").fill("Resort quote")
    d.get_by_label("Price (USD)").fill(price)
    d.get_by_role("button", name="Add option").click()
    closed(page)
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()


def add_and_split(page, name, amount, **dates):
    page.get_by_role("button", name="Add a cost").click()
    d = dialog(page)
    d.get_by_label("What is it?").fill(name)
    d.get_by_label("Vendor", exact=True).fill("Pine Lodge")
    d.get_by_label("Total for the group").fill(amount)
    for label, value in dates.items():
        d.get_by_label(label.replace("_", " ").capitalize(), exact=True).fill(value)
    d.get_by_role("button", name="Add cost").click()
    closed(page)
    page.get_by_role("button", name=f"Split this cost {name}").click()
    dialog(page).get_by_role("button", name="Preview the split").click()
    expect(dialog(page).get_by_text("every cent accounted for")).to_be_visible()


def pay(page, item, component):
    page.get_by_role("button", name=f"Record a payment for {item}, {component}").click()
    dialog(page).get_by_label("How it was paid").fill("Zelle")
    dialog(page).get_by_role("button", name="Record payment").click()
    closed(page)


def test_the_whole_trip(site, chrome):
    org_context, bo_context = chrome.new_context(), chrome.new_context(viewport={"width": 390, "height": 844})
    page, errors = org_context.new_page(), []
    phone = bo_context.new_page()
    for p in (page, phone):
        p.set_default_timeout(12000)
        p.on("pageerror", lambda e: errors.append(str(e)))

    bo = Person("Bo")

    # Accounts, email confirmation, group and trip
    email = register(page, "Avery")
    link = re.search(r"https?://\S+#token=\S+", mail_to(email, "#token=")).group(0)
    page.goto(link)
    expect(page.get_by_text("Your email is confirmed.")).to_be_visible()
    org = Person("Avery", email, PASSWORD)
    org.sign_in(page) if "/login" in page.url or page.get_by_role("button", name="Avery account menu").count() == 0 else None
    bo.sign_in(phone)
    page.goto(f"{SITE}/groups/create")
    group_name = f"Journey {uuid4().hex[:6]}"
    page.locator("input").first.fill(group_name)
    page.get_by_role("button", name=re.compile("create group", re.I)).click()
    page.wait_for_url(re.compile(r"/groups(/[0-9a-f-]{36})?$"))
    expect(page.get_by_text(group_name).first).to_be_visible()  # leaving mid-download is an error to Firefox
    page.goto(f"{SITE}/trips/create")
    page.locator("#group").select_option(label=group_name)
    page.locator("#name").fill("Pinehurst with friends")
    page.locator("#start-date").fill(day())
    page.locator("#end-date").fill(day(3))
    page.get_by_role("button", name=re.compile("create trip", re.I)).click()
    page.wait_for_url(re.compile(r"/trips/[0-9a-f-]{36}$"))
    trip = page.url.split("/")[-1]
    page.get_by_role("button", name="Start planning").click()
    dialog(page).get_by_role("button", name="Start planning").click()
    closed(page)
    page.get_by_role("button", name="I am in").click()
    expect(page.get_by_role("button", name="I am in")).to_have_attribute("aria-pressed", "true")

    # Invitation by private link
    tab(page, "People")
    page.get_by_role("button", name="Add people").click()
    dialog(page).get_by_label("Email").fill(bo.email)
    dialog(page).get_by_role("button", name="Create invitation link").click()
    invitation = dialog(page).get_by_label("Invitation link").input_value()
    page.keyboard.press("Escape")
    phone.goto(invitation)
    phone.get_by_role("button", name="Accept invitation").click()
    expect(phone.get_by_role("link", name="confirm your email")).to_be_visible()  # an unconfirmed account cannot join
    phone.goto(re.search(r"https?://\S+#token=\S+", mail_to(bo.email, "#token=")).group(0))
    expect(phone.get_by_text("Your email is confirmed.")).to_be_visible()
    phone.goto(invitation)
    phone.get_by_role("button", name="Accept invitation").click()
    phone.wait_for_url(f"**/trips/{trip}")
    phone.get_by_role("button", name="I am in").click()
    expect(phone.get_by_role("button", name="I am in")).to_have_attribute("aria-pressed", "true")

    # Decide
    tab(page, "Decide")
    page.get_by_role("button", name="Start a decision").click()
    dialog(page).get_by_label("What are you deciding?").fill("Where should we go?")
    dialog(page).get_by_label("How should people vote?").select_option("approval")
    dialog(page).get_by_label("Voting closes").fill((datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M"))
    dialog(page).get_by_role("button", name="Create and add options").click()
    page.wait_for_url(re.compile(r"/decide/[0-9a-f-]{36}$"))
    add_option(page, "Pinehurst", "950")
    add_option(page, "Kiawah", "1400")
    page.get_by_role("button", name="Open voting").click()
    page.get_by_role("checkbox", name="Pinehurst").check()
    page.get_by_role("button", name="Submit my vote").click()
    expect(page.get_by_text("Your vote has been successfully submitted.")).to_be_visible()
    tab(phone, "Decide")
    phone.get_by_role("link", name=re.compile("Where should we go")).click()
    phone.get_by_role("checkbox", name="Pinehurst").check()
    phone.get_by_text("Price", exact=True).last.click()
    phone.get_by_role("button", name="Submit my vote").click()
    expect(phone.get_by_text("Your vote has been successfully submitted.")).to_be_visible()
    page.reload()
    expect(page.get_by_text("2 of 2", exact=True)).to_be_visible()
    expect(page.get_by_text("100% (aim 80%)")).to_be_visible()
    page.get_by_role("button", name="Decide now").click()
    dialog(page).get_by_label("Why this option?").fill("Everyone approved it and it costs the least.")
    dialog(page).get_by_role("button", name="Finalize decision").click()
    closed(page)
    expect(page.get_by_role("region", name="Final decision")).to_contain_text("Pinehurst")
    phone.reload()
    expect(phone.get_by_role("region", name="Final decision")).to_contain_text("Everyone approved it")

    # Commit and pay
    tab(page, "Money")
    add_and_split(page, "Three nights", "901.01", deposit="300", deposit_due=day(1), balance_due=day(2))
    dialog(page).get_by_role("button", name="Approve this split").click()
    closed(page)
    tab(phone, "Money")
    expect(phone.get_by_text("GolfTrip Connect does not hold, move or process trip money", exact=False)).to_be_visible()
    pay(phone, "Three nights", "deposit")
    pay(phone, "Three nights", "balance")
    page.reload()
    received = page.get_by_role("button", name="I received this")
    for left in (1, 0):
        expect(received).to_have_count(left + 1)
        received.first.click()
        expect(received).to_have_count(left)
    page.get_by_role("button", name="My share").click()
    pay(page, "Three nights", "deposit")
    pay(page, "Three nights", "balance")
    page.get_by_role("button", name="The whole trip").click()
    for left in (1, 0):
        expect(received).to_have_count(left + 1)
        received.first.click()
        expect(received).to_have_count(left)
    totals = org.get(f"/trips/{trip}/finance")["totals"]
    assert (totals["cost"], totals["paid"], totals["balance"]) == ("901.01", "901.01", "0.00")

    # Play
    tab(page, "Home")
    for step in ("Confirm the trip", "Start the trip"):
        page.get_by_role("button", name=step).click()
        dialog(page).get_by_role("button", name=step).click()
        closed(page)
    for p in (page, phone):
        tab(p, "Play")
        p.get_by_role("button", name="Set mine").click()
        dialog(p).get_by_label("Handicap index").fill("0")
        dialog(p).get_by_label("Source").fill("Club card")
        dialog(p).get_by_role("button", name="Save handicap").click()
        closed(p)
    page.get_by_role("button", name="Add a course").click()
    d = dialog(page)
    d.get_by_label("Course", exact=True).fill("Journey nine")
    d.get_by_label("Scorecard source").fill("Synthetic test card")
    d.get_by_label("Holes", exact=True).select_option("9")
    d.get_by_label("This is sample data").check()
    for label, value in (("Tee 1", "White"), ("Rating", "36.0"), ("Slope", "113")):
        d.get_by_label(label, exact=True).first.fill(value)
    for i, par in enumerate(PARS, 1):
        d.get_by_label(f"Hole {i} par", exact=True).fill(str(par))
        d.get_by_label(f"Hole {i} stroke index", exact=True).fill(str(i))
    d.get_by_role("button", name="Add course").click()
    closed(page)
    page.get_by_role("button", name="Set up a round").click()
    dialog(page).get_by_label("Round name").fill("Opening nine")
    dialog(page).get_by_role("button", name="Create round").click()
    page.wait_for_url(re.compile(r"/play/[0-9a-f-]{36}$"))
    page.get_by_role("button", name="Start the round").click()
    phone.goto(page.url)
    for hole, par in enumerate(PARS, 1):
        phone.get_by_role("button", name=f"Avery Journey {par}", exact=True).click()
        phone.get_by_role("button", name=f"Bo Tester {par + (hole == 5)}", exact=True).click()
        if hole < 9:
            phone.get_by_role("button", name=f"Hole {hole + 1}", exact=True).click()
    expect(phone.get_by_text("All scores sent.")).to_be_visible()
    final = page.get_by_role("button", name="Make results final")
    expect(final).to_be_enabled(timeout=15000)
    final.click()
    expect(page.get_by_role("heading", name="Final results")).to_be_visible()
    expect(page.get_by_role("region", name="Net stroke play")).to_contain_text(re.compile(r"1Avery Journey.*36 \(Even\).*2Bo Tester.*37 \(\+1\)", re.S))

    # Close and remember
    page.goto(f"{SITE}/trips/{trip}/money")
    page.get_by_role("button", name="Vendor payment").click()
    dialog(page).get_by_label("Amount in US dollars").fill("901.01")
    dialog(page).get_by_role("button", name="Save").click()
    closed(page)
    tab(page, "Home")
    page.get_by_role("button", name="Mark as completed").click()
    dialog(page).get_by_role("button", name="Mark as completed").click()
    closed(page)
    tab(page, "Money")
    page.get_by_role("button", name="Check the numbers").click()
    page.get_by_role("button", name="Close the trip").click()
    expect(page.get_by_text("Finances closed on")).to_be_visible()
    tab(page, "Memories")
    expect(page.get_by_text("Avery Journey, 1 win")).to_be_visible()
    page.get_by_role("button", name="Write a new draft").click()
    expect(page.get_by_text("Draft, version 1")).to_be_visible(timeout=150000)
    tab(phone, "Memories") if phone.get_by_role("navigation", name="Trip").count() else phone.goto(f"{SITE}/trips/{trip}/memories")
    expect(phone.get_by_role("heading", name="Champions")).to_be_visible()
    assert phone.get_by_role("region", name="Trip recap").count() == 0  # not before an organizer approves it
    page.get_by_label("Add your own words").fill("Best nine holes of the year.")
    page.get_by_role("button", name="Approve and share").click()
    expect(page.get_by_role("region", name="Trip recap")).to_contain_text("Best nine holes of the year.")
    phone.reload()
    expect(phone.get_by_role("region", name="Trip recap")).to_contain_text("Avery Journey won")
    page.get_by_role("button", name="Start the next trip").click()
    dialog(page).get_by_label("Trip name").fill("Pinehurst again")
    dialog(page).get_by_role("button", name="Create trip").click()
    expect(page.get_by_role("heading", name="Pinehurst again")).to_be_visible()
    assert page.url.split("/")[-1] != trip
    assert org.get(f"/trips/{trip}/audit")["verified"] is True
    org_context.close()
    bo_context.close()
    assert errors == []
