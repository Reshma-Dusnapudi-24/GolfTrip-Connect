"""Itinerary, rooms, travel, all six games, rule changes, reopening a round and photos through the interface."""

import re
from io import BytesIO
from uuid import uuid4

from PIL import Image
from playwright.sync_api import expect

from conftest import PARS, SITE, Person, day, live_round, make_trip, now


def dialog(page):
    return page.get_by_role("dialog")


def closed(page):
    expect(dialog(page)).to_have_count(0)


def test_itinerary_rooms_and_travel(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    with ann.browser(chrome) as page, bo.browser(chrome, viewport={"width": 390, "height": 844}) as phone:
        page.goto(f"{SITE}/trips/{trip}/plan")
        page.get_by_role("button", name="Add to the plan").click()
        d = dialog(page)
        d.get_by_label("Title").fill("Morning round")
        d.get_by_label("Starts").fill(f"{day(1)}T08:10")
        d.get_by_label("Local time zone").select_option("America/Los_Angeles")
        d.get_by_role("button", name="Add and notify").click()
        closed(page)
        expect(page.get_by_text(re.compile("8:10 AM P[SD]T"))).to_be_visible()  # course time, wherever the reader is
        page.get_by_role("button", name="Change Morning round").click()
        d.get_by_label("Starts").fill(f"{day(1)}T09:20")
        d.get_by_role("button", name="Save and notify").click()
        closed(page)
        page.get_by_role("button", name="Add a room").click()
        for label, value in (("Property", "Pine Lodge"), ("Room number", "12"), ("Sleeps", "1")):
            d.get_by_label(label, exact=True).fill(value)
        d.get_by_role("button", name="Add room").click()
        closed(page)
        page.get_by_role("button", name="Assign 12").click()
        d.get_by_role("checkbox", name="Ann Tester").check()
        d.get_by_role("checkbox", name="Bo Tester").check()
        expect(d.get_by_role("button", name="Save")).to_be_disabled()  # one bed, two people
        d.get_by_role("checkbox", name="Ann Tester").uncheck()
        d.get_by_role("button", name="Save").click()
        closed(page)
        phone.goto(f"{SITE}/trips/{trip}/plan")
        expect(phone.get_by_text("Yours")).to_be_visible()
        phone.get_by_role("button", name="See changes to Morning round").click()
        expect(dialog(phone).get_by_text(re.compile("Starts at"))).to_be_visible()
        phone.keyboard.press("Escape")
        phone.get_by_role("group", name="Arriving").get_by_label("When, in your time zone").fill(f"{day()}T15:00")
        phone.get_by_role("group", name="Arriving").get_by_label("Airport or place").fill("RDU")
        phone.get_by_role("button", name="Save my travel").click()
        saved = phone.get_by_role("region", name="My saved travel")  # read first, not an open form
        expect(saved).to_contain_text("RDU")
        expect(phone.get_by_role("button", name="Save my travel")).to_have_count(0)
        page.reload()
        expect(page.get_by_role("region", name="Everyone's travel")).to_contain_text("RDU")


def test_all_six_games_can_be_set_up_and_played_to_a_final_result(site, chrome):
    four = [Person(n) for n in ("Ann", "Bo", "Cy", "Di")]
    ann = four[0]
    trip, _ = make_trip(four, "0.0")
    ann.post(f"/trips/{trip}/courses", {
        "name": "Test eighteen", "source": "Synthetic test card", "is_synthetic": True, "tees": [{"name": "White", "rating": "72.0", "slope": 113}],
        "holes": [{"number": i + 1, "par": p, "stroke_index": i + 1} for i, p in enumerate(PARS * 2)]})
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play")
        page.get_by_role("button", name="Set up a round").click()
        d = dialog(page)
        d.get_by_label("Round name").fill("Six games")
        teams = d.get_by_label("Team", exact=True)
        for i in range(4):
            teams.nth(i).select_option("AB"[i % 2])
        for game in ("Stableford", "Match play", "Skins", "Nassau", "Team best ball"):
            d.get_by_label("Add a game").select_option(label=game)
            d.get_by_role("button", name="Add game").click()
        d.get_by_role("button", name="Create round").click()
        page.wait_for_url(re.compile(r"/play/[0-9a-f-]{36}$"))
        rid = page.url.split("/")[-1]
        page.get_by_role("button", name="Start the round").click()
        expect(page.get_by_role("heading", name="Keep score")).to_be_visible()
        players = ann.get(f"/rounds/{rid}")["players"]
        best = next(p["id"] for p in players if p["name"].startswith("Ann"))
        ann.post(f"/rounds/{rid}/score-events:sync", {"device_id": "ann-phone-1", "events": [
            {"id": str(uuid4()), "player_id": p["id"], "hole": h + 1, "strokes": par - (p["id"] == best and h in (0, 9)), "parents": [], "device_seq": h, "recorded_at": now()}
            for p in players for h, par in enumerate(PARS * 2)]})
        page.reload()
        page.get_by_role("button", name="Make results final").click()
        expect(page.get_by_role("heading", name="Final results")).to_be_visible()
        for title in ("Net stroke play", "Stableford", "Match play", "Skins", "Nassau", "Team best ball"):
            expect(page.get_by_role("region", name=title, exact=True)).to_contain_text("Complete")
        expect(page.get_by_role("region", name="Match play")).to_contain_text("2 & 1")
        # Correcting a final round is explicit and keeps the reason
        page.get_by_role("button", name="Reopen to correct a score").click()
        d.get_by_label("Reason").fill("Hole 1 was entered wrong")
        d.get_by_role("button", name="Reopen", exact=True).click()
        closed(page)
        expect(page.get_by_role("button", name="Make results final")).to_be_visible()


def test_rule_changes_start_after_the_holes_already_played(site, chrome):
    ann = Person("Ann")
    trip, rid, part = live_round([ann])
    ann.post(f"/rounds/{rid}/score-events:sync", {"device_id": "ann-phone-1", "events": [
        {"id": str(uuid4()), "player_id": part["Ann"], "hole": 1, "strokes": 4, "parents": [], "device_seq": 1, "recorded_at": now()}]})
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        page.get_by_role("button", name="Change players or games").click()
        d = dialog(page)
        d.get_by_label("Handicap allowance, percent").fill("0")
        d.get_by_label("Reason players will see").fill("Playing gross from here")
        d.get_by_role("button", name="Save changes").click()
        expect(d.get_by_role("alert")).to_be_visible()  # hole 1 is already played
        d.get_by_label("Starting from hole").fill("2")
        d.get_by_role("button", name="Save changes").click()
        closed(page)
        page.get_by_text("Rule changes").click()
        expect(page.get_by_text("from hole 2: Playing gross from here")).to_be_visible()


def test_photos_are_added_chosen_and_deleted(site, chrome):
    ann = Person("Ann")
    trip, _ = make_trip([ann])
    raw = BytesIO()
    Image.new("RGB", (900, 600), (20, 60, 40)).save(raw, "JPEG")
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/memories")
        page.get_by_role("button", name="Add a photo").click()
        dialog(page).get_by_label("Photo", exact=True).set_input_files({"name": "a.jpg", "mimeType": "image/jpeg", "buffer": raw.getvalue()})
        dialog(page).get_by_label("Caption").fill("First tee")
        dialog(page).get_by_role("button", name="Add photo").click()
        closed(page)
        image = page.get_by_role("img", name="First tee")
        expect(image).to_be_visible()
        assert image.evaluate("i => i.decode().then(() => i.naturalWidth)") == 900
        page.get_by_label("In the trip story").click()
        expect(page.get_by_label("In the trip story")).to_be_checked()
        page.get_by_role("button", name="Delete", exact=True).click()
        dialog(page).get_by_role("button", name="Delete photo").click()
        expect(page.get_by_text("No photos yet")).to_be_visible()
