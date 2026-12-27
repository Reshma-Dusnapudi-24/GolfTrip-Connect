"""Browser tests against the built site. Run with: bash scripts/test_e2e.sh"""

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright

sys.path.insert(0, os.path.dirname(__file__))
from stack import API, MAIL, ROOT, SITE, stack  # noqa: E402

PASSWORD = "Fairway-" + uuid4().hex[:12]
expect.set_options(timeout=8000)


def day(n: int = 0) -> str:
    return (date.today() + timedelta(days=n)).isoformat()


@pytest.fixture(scope="session")
def site():
    """Uses a stack that is already running (scripts/test_e2e.sh), or starts one."""
    try:
        urllib.request.urlopen(SITE, timeout=1)
        yield SITE
    except OSError:
        with stack():
            yield SITE


@pytest.fixture(scope="session")
def demo(site):
    """The labelled demo data, added once."""
    env = {**os.environ, "POSTGRES_DB": os.environ.get("E2E_DB", "golftrip_e2e_v3"), "PYTHONPATH": str(ROOT / "backend")}
    subprocess.run([sys.executable, "-m", "app.demo.seed"], cwd=ROOT / "backend", env=env, check=True, stdout=subprocess.DEVNULL)
    return os.environ["DEMO_PASSWORD"]


@pytest.fixture(scope="session")
def chrome(site):
    with sync_playwright() as p:
        # E2E_BROWSER=firefox or webkit runs the same journeys on Playwright's builds of those engines.
        engine = os.environ.get("E2E_BROWSER", "chrome")
        browser = p.chromium.launch(channel="chrome") if engine == "chrome" else getattr(p, engine).launch()
        yield browser
        browser.close()


class Person:
    """One signed-in account, usable through the API and through a browser."""

    def __init__(self, first: str, email: str | None = None, password: str = PASSWORD):
        self.first, self.email, self.password = first, email or f"{first.lower()}.{uuid4().hex[:10]}@example.com", password
        if email is None:
            self.id = self.call("POST", "/auth/register", {"email": self.email, "password": password, "first_name": first,
                                                           "last_name": "Tester", "time_zone": "America/New_York"}, token=None)["id"]
        session = self.call("POST", "/auth/login", {"email": self.email, "password": password}, token=None)
        self.token, self.id = session["access_token"], session["user"]["id"]

    def call(self, method, path, body=None, token="", expect_status=None):
        headers = {"Content-Type": "application/json"}
        if token is not None:
            headers["Authorization"] = f"Bearer {token or self.token}"
        request = urllib.request.Request(f"{API}/api{path}", json.dumps(body).encode() if body is not None else None, headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        if expect_status is not None:
            assert status == expect_status, (method, path, status, raw[:300])
        else:
            assert status < 300, (method, path, status, raw[:300])
        return json.loads(raw) if raw else None

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.call("POST", path, body, **kw)

    def sign_in(self, page: Page) -> Page:
        page.goto(f"{SITE}/login")
        page.get_by_label("Email address").fill(self.email)
        page.get_by_label("Password", exact=True).fill(self.password)
        page.get_by_role("button", name="Sign in").click()
        page.wait_for_url("**/dashboard")
        # Let the dashboard arrive: leaving while its code is still loading is reported as an error by Firefox.
        expect(page.get_by_role("heading", level=1).first).to_be_visible()
        return page

    @contextmanager
    def browser(self, chrome: Browser, **options):
        """Fails on any uncaught script error."""
        context = chrome.new_context(**options)
        page, errors = context.new_page(), []
        page.on("pageerror", lambda e: errors.append(str(e)))
        yield self.sign_in(page)
        context.close()
        assert errors == []


def mail_to(address: str, contains: str) -> str:
    """Reads the mock mailbox the worker writes to."""
    for _ in range(100):
        for path in sorted(MAIL.glob("*.txt"), reverse=True) if MAIL.exists() else []:
            text = path.read_text(encoding="utf-8")
            if f"To: {address}" in text and contains in text:
                return text
        time.sleep(0.2)
    raise AssertionError(f"No message to {address} containing {contains!r}")


def told(person: Person, words: str) -> None:
    """The worker delivers in-app messages shortly after the change that caused them."""
    for _ in range(100):
        if any(words.lower() in f"{n['title']} {n['body']}".lower() for n in person.get("/notifications")["items"]):
            return
        time.sleep(0.2)
    raise AssertionError(f"{person.first} was never told {words!r}")


PARS = [4, 3, 5, 4, 4, 3, 5, 4, 4]


def make_trip(golfers: list[Person], handicap: str | None = None) -> tuple[str, dict[str, str]]:
    """A trip in planning with everyone confirmed. The first person organizes. Returns it and participant IDs by name."""
    org = golfers[0]
    group = org.post("/groups", {"name": f"E2E {uuid4().hex[:8]}"})["id"]
    trip = org.post("/trips", {"group_id": group, "name": "E2E round trip", "start_date": day(), "end_date": day(2)})["id"]
    for p in golfers[1:]:
        org.post(f"/groups/{group}/members", {"user_id": p.id, "role": "player"})
        org.post(f"/trips/{trip}/participants", {"user_id": p.id, "role": "player"})
    org.call("PATCH", f"/trips/{trip}/status", {"status": "planning"})
    for p in golfers:
        p.call("PATCH", f"/trips/{trip}/rsvp", {"status": "confirmed"})
        if handicap is not None:
            p.post(f"/trips/{trip}/handicaps", {"index": handicap, "source": "Test", "method": "self_reported", "effective_date": day()})
    by_user = {r["user_id"]: r["participant_id"] for r in org.get(f"/trips/{trip}/roster")}
    return trip, {p.first: by_user[p.id] for p in golfers}


def live_round(golfers: list[Person], games=None, **extra) -> tuple[str, str, dict[str, str]]:
    """A trip with one live nine-hole round, set up through the API."""
    org = golfers[0]
    trip, parts = make_trip(golfers, "0.0")
    course = org.post(f"/trips/{trip}/courses", {
        "name": "Test nine", "source": "Synthetic test card", "is_synthetic": True, "tees": [{"name": "White", "rating": "36.0", "slope": 113}],
        "holes": [{"number": i + 1, "par": p, "stroke_index": i + 1} for i, p in enumerate(PARS)]})["id"]
    rid = org.post(f"/trips/{trip}/rounds", {
        "name": "Test round", "course_id": course, "play_date": day(), **extra,
        "players": [{"participant_id": parts[p.first], "tee": "White", "team": "AB"[i % 2], "group": 1} for i, p in enumerate(golfers)],
        "games": games or [{"key": "net", "type": "stroke", "title": "Stroke play"}]})["id"]
    org.post(f"/rounds/{rid}:start")
    return trip, rid, parts


def now() -> str:
    return datetime.now(timezone.utc).isoformat()
