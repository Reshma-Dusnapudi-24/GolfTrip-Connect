"""Bad input, seen as a user sees it: named field, highlighted box, nothing saved."""

from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import expect

from conftest import SITE, Person, day, make_trip


def test_rooms_refuse_meaningless_and_repeated_entries(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/plan")
        dialog = page.get_by_role("dialog")
        property_box = dialog.get_by_label("Property")

        def add_room(place, room, sleeps="2"):
            property_box.fill(place)
            dialog.get_by_label("Room number").fill(room)
            dialog.get_by_label("Sleeps").fill(sleeps)
            dialog.get_by_role("button", name="Add room").click()

        page.get_by_role("button", name="Add a room").click()
        add_room("...---...", "101")
        expect(dialog.get_by_role("alert")).to_contain_text("Enter the property")
        expect(property_box).to_have_attribute("aria-invalid", "true")
        property_box.fill("Desert Lodge")
        expect(property_box).not_to_have_attribute("aria-invalid", "true")

        add_room("Desert Lodge", "101")
        expect(dialog).to_have_count(0)
        page.get_by_role("button", name="Add a room").click()
        add_room("desert lodge", " 101 ")
        expect(dialog.get_by_role("alert")).to_contain_text("is already listed")
    assert [r["name"] for r in ann.get(f"/trips/{trip}/resources")] == ["101"]


def test_sign_up_explains_names_and_phone(site, chrome):
    context = chrome.new_context()
    page = context.new_page()
    page.goto(f"{SITE}/register")
    page.get_by_label("First name").fill("...")
    page.get_by_label("Last name").fill("123")
    page.get_by_label("Phone (optional)").fill("call me")
    page.get_by_role("button", name="Create account").click()
    for message in ("First name needs at least one letter", "Last name needs at least one letter", "at least 7 digits"):
        expect(page.get_by_text(message, exact=False)).to_be_visible()
    context.close()


def test_simultaneous_submissions_create_one_record(site):
    """Six identical requests at once, as from a stuck button or a retrying client."""
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    pars = [{"number": i + 1, "par": 4, "stroke_index": i + 1} for i in range(9)]
    requests = {
        "resources": {"kind": "room", "place": "Lodge", "name": "1", "room_type": "shared", "capacity": 2},
        "itinerary": {"kind": "meal", "title": "Dinner", "starts_at": f"{day(1)}T19:00:00+00:00", "time_zone": "UTC"},
        "documents": {"title": "Booking", "url": "https://example.com/booking.pdf"},
        "cost-commitments": {"vendor": "Lodge", "description": "Rooms", "category": "lodging", "amount": "100.00", "balance_due": day(60)},
        "courses": {"name": "Nine", "source": "Card", "holes": pars, "tees": [{"name": "White", "rating": "36.0", "slope": 113}]},
    }
    for path, body in requests.items():
        def send(_, path=path, body=body):
            try:
                ann.post(f"/trips/{trip}/{path}", body)
                return "saved"
            except AssertionError as refused:
                return "duplicate" if "409" in str(refused) else str(refused)

        with ThreadPoolExecutor(6) as pool:
            results = sorted(pool.map(send, range(6)))
        assert results == ["duplicate"] * 5 + ["saved"], (path, results)


def test_the_reported_room_entry_is_refused_and_an_old_room_can_be_corrected(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, _ = make_trip([ann, bo])
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/plan")
        dialog = page.get_by_role("dialog")
        number = dialog.get_by_label("Room number")
        sent = []
        page.on("request", lambda r: sent.append(r.url) if r.method != "GET" and "/resources" in r.url else None)

        page.get_by_role("button", name="Add a room").click()
        dialog.get_by_label("Property").fill("Fairmont Scottsdale Princess")
        dialog.get_by_label("Sleeps").fill("2")
        for bad in ("nvc nknkv mv", "idjc", "abc", "   ", "101!"):
            number.fill(bad)
            dialog.get_by_role("button", name="Add room").click()
            expect(number).to_have_attribute("aria-invalid", "true")
        number.fill("nvc nknkv mv")
        expect(dialog.get_by_role("alert")).to_have_text("Enter a room number such as 101, A101 or A-101")
        for capacity in ("0", "-1", "1.5", "two"):
            dialog.get_by_label("Sleeps").fill(capacity)
            expect(dialog.get_by_text("Enter a whole number from 1 to 60")).to_be_visible()
        dialog.get_by_label("Sleeps").fill("2")
        dialog.get_by_label("Beds").select_option("Other")
        dialog.get_by_label("Describe the beds").fill("ncmm")
        dialog.get_by_role("button", name="Add room").click()
        expect(dialog.get_by_text("Say what kind of beds", exact=False)).to_be_visible()
        assert sent == []  # nothing left the browser
        assert ann.get(f"/trips/{trip}/resources") == []
        page.reload()
        expect(page.get_by_text("No rooms or rides yet")).to_be_visible()

        for good, beds in (("101", "1 king"), ("A-101", "2 queens")):
            page.get_by_role("button", name="Add a room").click()
            dialog.get_by_label("Property").fill("Fairmont Scottsdale Princess")
            number.fill(good)
            dialog.get_by_label("Sleeps").fill("2")
            dialog.get_by_label("Beds").select_option(beds)
            dialog.get_by_role("button", name="Add room").click()
            expect(dialog).to_have_count(0)
            expect(page.get_by_role("heading", name=good, exact=True)).to_be_visible()

        page.get_by_role("button", name="Add a room").click()
        dialog.get_by_label("Property").fill("fairmont scottsdale princess")
        number.fill("a-101")
        dialog.get_by_label("Sleeps").fill("2")
        dialog.get_by_role("button", name="Add room").click()
        expect(dialog.get_by_text("a-101 is already listed at this property")).to_be_visible()
        dialog.get_by_role("button", name="Close").click()

        page.get_by_role("button", name="Edit 101", exact=True).click()
        number.fill("words only")
        dialog.get_by_role("button", name="Save room").click()
        expect(number).to_have_attribute("aria-invalid", "true")
        number.fill("107")
        dialog.get_by_role("button", name="Save room").click()
        expect(dialog).to_have_count(0)
        page.reload()
        expect(page.get_by_role("heading", name="107", exact=True)).to_be_visible()
    assert sorted(r["name"] for r in ann.get(f"/trips/{trip}/resources")) == ["107", "A-101"]
    ann.post(f"/trips/{trip}/resources", {"kind": "room", "place": "Lodge", "name": "nvc nknkv mv", "room_type": "shared",
                                          "capacity": 2}, expect_status=422)
