"""Travel details and the starting city are read first; the form opens only to change them.

A usability enhancement added after manual testing.
"""

from playwright.sync_api import expect

from conftest import SITE, Person, day, make_trip


def test_saved_travel_is_a_summary_until_edit_is_chosen(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    # A browser far from the server's and the account's time zone: what is typed must be what is read back.
    with bo.browser(chrome, timezone_id="Asia/Kolkata") as page:
        page.goto(f"{SITE}/trips/{trip}/plan")
        arriving = page.get_by_role("group", name="Arriving")
        expect(page.get_by_role("button", name="Cancel", exact=True)).to_have_count(0)  # nothing saved to go back to
        arriving.get_by_label("When, in your time zone").fill(f"{day(30)}T15:45")
        arriving.get_by_label("Airport or place").fill("Phoenix Sky Harbor")
        arriving.get_by_label("Flight number or detail").fill("AA 100")
        page.get_by_label("Room request").fill("Ground floor")
        page.get_by_label("Ride request").fill("One seat from the airport")
        page.get_by_role("button", name="Save my travel").click()

        summary = page.get_by_role("region", name="My saved travel")
        expect(summary.get_by_text("Travel details saved.")).to_be_visible()
        for text in ("Phoenix Sky Harbor", "AA 100", "Flight", "3:45 PM", "Ground floor", "One seat from the airport", "Not added"):
            expect(summary).to_contain_text(text)
        expect(page.get_by_role("button", name="Save my travel")).to_have_count(0)
        stored = bo.get(f"/trips/{trip}/travel/me")["arrival"]["at"]
        assert "T10:15:00" in stored  # 15:45 in Kolkata

        page.reload()
        expect(summary).to_contain_text("3:45 PM")
        expect(page.get_by_text("Travel details saved.")).to_have_count(0)

        # Edit opens with the saved values; Cancel throws the changes away.
        summary.get_by_role("button", name="Edit travel details").click()
        expect(arriving.get_by_label("When, in your time zone")).to_have_value(f"{day(30)}T15:45")
        expect(arriving.get_by_label("Flight number or detail")).to_have_value("AA 100")
        expect(page.get_by_label("Room request")).to_have_value("Ground floor")
        arriving.get_by_label("Airport or place").fill("Somewhere else")
        page.get_by_role("button", name="Cancel", exact=True).click()
        expect(summary).to_contain_text("Phoenix Sky Harbor")
        summary.get_by_role("button", name="Edit travel details").click()
        expect(arriving.get_by_label("Airport or place")).to_have_value("Phoenix Sky Harbor")

        # A refused save keeps the form and what was typed, and says why.
        page.get_by_role("group", name="Leaving").get_by_label("When, in your time zone").fill(f"{day(29)}T09:00")
        page.get_by_role("group", name="Leaving").get_by_label("Airport or place").fill("Phoenix Sky Harbor")
        page.get_by_role("button", name="Save my travel").click()
        expect(page.get_by_role("alert").first).to_be_visible()
        expect(page.get_by_role("group", name="Leaving").get_by_label("Airport or place")).to_have_value("Phoenix Sky Harbor")
        expect(page.get_by_text("Travel details saved.")).to_have_count(0)
        assert bo.get(f"/trips/{trip}/travel/me")["departure"] is None

        # A lost connection is reported, the form stays with what was typed, and nothing is stored.
        page.get_by_role("group", name="Leaving").get_by_label("When, in your time zone").fill(f"{day(33)}T09:00")
        page.context.set_offline(True)
        page.get_by_role("button", name="Save my travel").click()
        # Waits for this message, not the earlier refusal that may still be on screen.
        expect(page.get_by_role("alert").filter(has_text="You appear to be offline")).to_be_visible()
        expect(page.get_by_role("group", name="Leaving").get_by_label("Airport or place")).to_have_value("Phoenix Sky Harbor")
        assert bo.get(f"/trips/{trip}/travel/me")["departure"] is None
        page.context.set_offline(False)
        page.get_by_role("button", name="Save my travel").click()
        expect(summary.get_by_text("Travel details saved.")).to_be_visible()

    # Private: another golfer sees neither the summary nor the organizers' table.
    ann.call("PUT", f"/trips/{trip}/travel/me", {"room_request": "Organizer's own"})
    with bo.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/plan")
        expect(page.get_by_role("region", name="My saved travel")).to_contain_text("Phoenix Sky Harbor")
        expect(page.get_by_text("Organizer's own")).to_have_count(0)
        expect(page.get_by_role("region", name="Everyone's travel")).to_have_count(0)


def test_the_starting_city_is_read_first_and_cancel_keeps_it(site, chrome):
    ann = Person("Ann")
    trip, _ = make_trip([ann])
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}")
        field = page.get_by_label("Where I will travel from")
        field.fill("Durham")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.get_by_text("Starting point saved.")).to_be_visible()
        expect(field).to_have_count(0)
        page.get_by_role("button", name="Change starting city").click()
        expect(field).to_have_value("Durham")
        field.fill("Raleigh")
        page.get_by_role("button", name="Cancel", exact=True).click()
        expect(field).to_have_count(0)
        expect(page.get_by_text("Durham", exact=True).first).to_be_visible()
    assert ann.get(f"/trips/{trip}/assumptions")["my_origin"] == "Durham"
