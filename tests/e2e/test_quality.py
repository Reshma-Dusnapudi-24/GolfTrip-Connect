"""WCAG 2.2 AA checks, small screens, keyboard use and response times, on the demo data."""

import statistics
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from playwright.sync_api import expect

from conftest import ROOT, SITE, Person

AXE = (ROOT / "frontend/node_modules/axe-core/axe.min.js").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def olivia(demo):
    return Person("Olivia", "demo.olivia@example.com", demo)


@pytest.fixture(scope="module")
def pages(olivia):
    trips = {t["name"].removeprefix("Demo: "): t["id"] for t in olivia.get("/trips?limit=100")["items"]}
    lake, past, nxt = trips["Lake Weekend"], trips["Fairhaven 2026"], trips["Spring 2027"]
    rid = olivia.get(f"/trips/{lake}/rounds")[0]["id"]
    did = olivia.get(f"/trips/{nxt}/decisions")[0]["id"]
    done = olivia.get(f"/trips/{past}/decisions")[0]["id"]
    return ["/dashboard", "/trips", "/trips/create", "/groups", "/preferences", "/status", f"/trips/{nxt}", f"/trips/{nxt}/edit", f"/trips/{nxt}/decide/{did}",
            f"/trips/{past}/decide/{done}", f"/trips/{past}/memories", *(f"/trips/{lake}/{t}" for t in ("people", "plan", "money", "play")), f"/trips/{lake}/play/{rid}"]


def settle(page):
    page.wait_for_load_state("networkidle")
    expect(page.get_by_text("Loading…")).to_have_count(0)


def axe(page, where):
    page.evaluate(AXE)
    found = page.evaluate("""async () => (await axe.run(document, {runOnly: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']})).violations
        .map(v => `${v.id}: ${v.nodes.length} x ${v.nodes[0].target} ${v.nodes[0].failureSummary.slice(0, 160)}`)""")
    return [f"{where} {v}" for v in found]


@pytest.mark.parametrize("width", [1360, 390, 320])
def test_no_accessibility_violations_or_sideways_scrolling(olivia, pages, chrome, width):
    problems = []
    with olivia.browser(chrome, viewport={"width": width, "height": 900}) as page:
        for path in pages:
            page.goto(SITE + path)
            settle(page)
            wide = page.evaluate("""() => document.documentElement.scrollWidth <= innerWidth ? null : [...document.querySelectorAll('body *')]
                .filter(e => e.getBoundingClientRect().right > innerWidth + 1).slice(0, 3).map(e => `${e.tagName} ${String(e.className).slice(0, 60)}`).join(' | ')""")
            if wide is not None:
                problems.append(f"{path} scrolls sideways at {width}px: {wide}")
            if width != 320:
                problems += axe(page, path)
    print(*(f"\nNOTE {p}" for p in problems))
    assert problems == []


def test_dialogs_are_accessible(olivia, pages, chrome):
    problems = []
    money, play, plan = (next(p for p in pages if p.endswith(x)) for x in ("/money", "/play", "/plan"))
    with olivia.browser(chrome) as page:
        for path, button in ((money, "Add a cost"), (money, "Change split"), (money, "Send reminders"), (play, "Set up a round"), (play, "Add a course"), (plan, "Add to the plan")):
            page.goto(SITE + path)
            settle(page)
            # From the keyboard: that is who needs focus returned, and Safari does not focus a button on click.
            page.get_by_role("button", name=button).first.press("Enter")
            expect(page.get_by_role("dialog")).to_be_visible()
            problems += axe(page, button)
            page.keyboard.press("Escape")
            expect(page.get_by_role("dialog")).to_have_count(0)
            assert page.evaluate("document.activeElement.tagName") == "BUTTON", f"focus was lost after {button}"
    assert problems == []


def test_public_pages_are_accessible(site, chrome):
    problems = []
    for path in ("/login", "/register"):
        page = chrome.new_page()
        page.goto(SITE + path)
        settle(page)
        problems += axe(page, path)
        page.close()
    assert problems == []


def test_read_requests_stay_under_500_ms_at_p95(olivia, pages):
    trip = next(p for p in pages if p.endswith("/money")).split("/")[2]
    rid = next(p for p in pages if "/play/" in p).split("/")[-1]
    urls = [f"/trips/{trip}{x}" for x in ("", "/finance", "/finance/me", "/actions", "/actions/group", "/itinerary", "/leaderboard", "/roster", "/archive")] + [f"/rounds/{rid}", "/trips"]

    def timed(url):
        start = time.perf_counter()
        olivia.get(url)
        return url, (time.perf_counter() - start) * 1000
    with ThreadPoolExecutor(4) as pool:
        rows = list(pool.map(timed, urls * 20))
    times = sorted(t for _, t in rows)
    p95 = times[int(len(times) * 0.95)]
    slow = max(urls, key=lambda u: statistics.median(t for x, t in rows if x == u))
    print(f"NOTE {len(times)} reads, 4 at a time: median {statistics.median(times):.0f} ms, P95 {p95:.0f} ms, slowest {slow.split('/')[-1]}")
    assert p95 < 500


def test_phone_screens_are_usable_quickly_on_4g(olivia, pages, chrome):
    """Lighthouse-style mobile 4G: 150 ms round trips, 1.6 Mbit/s down, a CPU four times slower."""
    if chrome.browser_type.name != "chromium":
        pytest.skip("Network and CPU throttling need Chromium")
    slow = {"offline": False, "latency": 150, "downloadThroughput": 1.6e6 / 8, "uploadThroughput": 750e3 / 8}
    money, play = next(p for p in pages if p.endswith("/money")), next(p for p in pages if "/play/" in p)
    for path, ready in ((money, "Collected"), (play, "Keep score")):
        with olivia.browser(chrome, viewport={"width": 390, "height": 844}) as page:
            page.evaluate("navigator.serviceWorker.ready.then(() => 1)")
            cdp = page.context.new_cdp_session(page)
            cdp.send("Network.enable")
            cdp.send("Network.emulateNetworkConditions", slow)
            cdp.send("Emulation.setCPUThrottlingRate", {"rate": 4})
            start = time.perf_counter()
            page.goto(SITE + path, wait_until="commit")
            expect(page.get_by_text(ready, exact=True).first).to_be_visible(timeout=20000)
            took = time.perf_counter() - start
            print(f"\nNOTE repeat visit on 4G, {ready}: {took * 1000:.0f} ms")
            assert took < 5
