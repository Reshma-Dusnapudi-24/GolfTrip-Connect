"""RG-004: a round can be scored offline without losing data."""

import statistics
import tempfile
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

from conftest import PARS, SITE, Person, live_round, now

PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True}


def scores(person, rid):
    return {(s["player_id"], s["hole"]): s["strokes"] for s in person.get(f"/rounds/{rid}")["scores"] if s["result"] == "strokes"}


def test_scoring_offline_survives_reload_and_a_browser_restart(site):
    ann, bo = Person("Ann"), Person("Bo")
    trip, rid, part = live_round([ann, bo])
    url = f"{SITE}/trips/{trip}/play/{rid}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile, sync_playwright() as p:
        context = p.chromium.launch_persistent_context(profile, channel="chrome", **PHONE)
        page = ann.sign_in(context.pages[0])
        page.goto(url)
        expect(page.get_by_text("All scores sent.")).to_be_visible()
        page.wait_for_function("navigator.serviceWorker.controller !== null || navigator.serviceWorker.ready.then(() => true)")

        context.set_offline(True)
        for hole in (1, 2, 3):
            for name in ("Ann", "Bo"):
                page.get_by_role("button", name=f"{name} Tester {PARS[hole - 1]}", exact=True).click()
            page.get_by_role("button", name=f"Hole {hole + 1}", exact=True).click()
        expect(page.get_by_text("6 scores saved on this device, waiting to send.")).to_be_visible()
        assert scores(ann, rid) == {}

        page.reload()
        expect(page.get_by_text("6 scores saved on this device")).to_be_visible()
        context.close()

        context = p.chromium.launch_persistent_context(profile, channel="chrome", offline=True, **PHONE)
        page = context.pages[0]
        page.goto(f"{SITE}/dashboard")
        expect(page.get_by_role("heading", name="You are offline")).to_be_visible()
        page.get_by_role("link", name="Test round").click()
        expect(page.get_by_text("6 scores saved on this device")).to_be_visible()
        expect(page.get_by_text("Hole 4").first).to_be_visible()
        page.get_by_role("button", name="Ann Tester 4", exact=True).click()
        expect(page.get_by_text("7 scores saved on this device")).to_be_visible()

        context.set_offline(False)
        expect(page.get_by_text("All scores sent.")).to_be_visible(timeout=15000)
        context.close()
    expected = {(part[n], h): PARS[h - 1] for n in ("Ann", "Bo") for h in (1, 2, 3)} | {(part["Ann"], 4): 4}
    assert scores(bo, rid) == expected


def test_a_lost_reply_never_loses_or_doubles_a_score(site, chrome):
    ann = Person("Ann")
    trip, rid, part = live_round([ann])
    with ann.browser(chrome, service_workers="block", **PHONE) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        dropped = []

        def lose_reply(route):
            route.fetch()  # the server stores it, but the phone never hears back
            dropped.append(1)
            route.abort("connectionreset")
        page.route("**/score-events:sync", lose_reply)
        page.get_by_role("button", name="Ann Tester 5", exact=True).click()
        expect(page.get_by_text("1 score saved on this device, waiting to send.")).to_be_visible()
        assert dropped
        page.unroute("**/score-events:sync")
        expect(page.get_by_text("All scores sent.")).to_be_visible(timeout=15000)
    history = ann.get(f"/rounds/{rid}/score-events?player_id={part['Ann']}&hole=1")
    assert [e["strokes"] for e in history] == [5]


def test_corrections_made_offline_keep_only_the_last_value(site, chrome):
    ann = Person("Ann")
    trip, rid, part = live_round([ann])
    with ann.browser(chrome, **PHONE) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        expect(page.get_by_text("All scores sent.")).to_be_visible()
        page.context.set_offline(True)
        for n in (6, 4, 5):
            page.get_by_role("button", name=f"Ann Tester {n}", exact=True).click()
            expect(page.get_by_role("button", name=f"Ann Tester {n}", exact=True)).to_have_attribute("aria-pressed", "true")
        page.context.set_offline(False)
        expect(page.get_by_text("All scores sent.")).to_be_visible(timeout=15000)
    state = ann.get(f"/rounds/{rid}")
    assert scores(ann, rid) == {(part["Ann"], 1): 5} and state["conflicts"] == []


def test_two_scorers_disagree_and_the_organizer_settles_it(site, chrome):
    ann, bo = Person("Ann"), Person("Bo")
    trip, rid, part = live_round([ann, bo])
    bo.post(f"/rounds/{rid}/score-events:sync", {"device_id": "bo-phone-1", "events": [
        {"id": str(uuid4()), "player_id": part["Bo"], "hole": 1, "strokes": 4, "parents": [], "device_seq": 1, "recorded_at": now()}]})
    ann.post(f"/rounds/{rid}/score-events:sync", {"device_id": "ann-phone-1", "events": [
        {"id": str(uuid4()), "player_id": part["Bo"], "hole": 1, "strokes": 6, "parents": [], "device_seq": 1, "recorded_at": now()}]})
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        expect(page.get_by_text("1 score to settle: Bo Tester, hole 1")).to_be_visible()
        expect(page.get_by_role("button", name="Make results final")).to_be_disabled()
        page.get_by_role("button", name="Bo Tester hole 1: conflict").click()
        page.get_by_label("Strokes", exact=True).fill("5")
        page.get_by_label("How was this settled?").fill("Bo and Ann recounted it")
        page.get_by_role("button", name="Settle this score").click()
        expect(page.get_by_role("button", name="Bo Tester hole 1: 5")).to_be_visible()
    assert scores(bo, rid)[(part["Bo"], 1)] == 5


def test_refused_scores_stay_on_screen(site, chrome):
    ann = Person("Ann")
    trip, rid, _ = live_round([ann], games=[{"key": "s", "type": "stableford", "title": "Points"}])
    with ann.browser(chrome) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        expect(page.get_by_text("All scores sent.")).to_be_visible()
        page.context.set_offline(True)
        page.get_by_role("button", name="Ann Tester 4", exact=True).click()
        expect(page.get_by_text("1 score saved on this device")).to_be_visible()
        part = ann.get(f"/rounds/{rid}")["players"][0]["id"]  # meanwhile another device finishes the round
        ann.post(f"/rounds/{rid}/score-events:sync", {"device_id": "ann-tablet", "events": [
            {"id": str(uuid4()), "player_id": part, "hole": h, "strokes": 4, "parents": [], "device_seq": h, "recorded_at": now()} for h in range(1, 10)]})
        ann.post(f"/rounds/{rid}:finalize")
        page.context.set_offline(False)
        expect(page.get_by_text("These scores were not accepted")).to_be_visible(timeout=15000)
        expect(page.get_by_text("Ann Tester, hole 1: 4. This round is final")).to_be_visible()


def test_a_score_shows_as_saved_within_100_ms(site, chrome):
    ann = Person("Ann")
    trip, rid, _ = live_round([ann])
    with ann.browser(chrome, **PHONE) as page:
        page.goto(f"{SITE}/trips/{trip}/play/{rid}")
        expect(page.get_by_text("All scores sent.")).to_be_visible()
        page.context.set_offline(True)
        # Time from tap to the durable, on-screen score. Alternates values so each tap is a new entry.
        times = page.evaluate("""async () => {
          const out = []
          for (let i = 0; i < 40; i++) {
            const b = document.querySelector(`button[aria-label="Ann Tester ${4 + (i % 2)}"]`)
            const t = performance.now(); b.click()
            while (b.getAttribute('aria-pressed') !== 'true') await new Promise(r => { const c = new MessageChannel(); c.port1.onmessage = r; c.port2.postMessage(0) })
            out.push(performance.now() - t)
          }
          return out.sort((a, b) => a - b)
        }""")
    print(f"local score: median {statistics.median(times):.1f} ms, P95 {times[37]:.1f} ms")
    assert times[37] < 100
