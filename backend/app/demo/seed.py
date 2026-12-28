"""Adds three clearly labelled demo trips, through the real API so every rule applies.

Fictional people, courses and prices. Runs once, only adds rows, and refuses to run in production.
"""

import logging
import os
import sys
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlalchemy import delete, or_, select

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.database.models import Group, RefreshSession, User
from app.database.session import SessionLocal
from app.main import app
from app.modules.notifications.models import OutboxEvent
from app.workers.runner import MAX_ATTEMPTS

PEOPLE = {
    "olivia": ("Olivia", "Hart"), "marcus": ("Marcus", "Reed"), "priya": ("Priya", "Nair"), "diego": ("Diego", "Alvarez"),
    "tom": ("Tom", "Becker"), "hannah": ("Hannah", "Cole"), "sam": ("Sam", "Whitfield"), "jo": ("Jo", "Lindqvist"),
    "lena": ("Lena", "Ortiz"), "omar": ("Omar", "Haddad"), "ruth": ("Ruth", "Okafor"), "ben": ("Ben", "Sato"),
    "wade": ("Wade", "Ellis"), "gale": ("Gale", "Guest"), "spencer": ("Spencer", "Tator"), "sofia": ("Sofia", "Support"),
}
GOLFERS = list(PEOPLE)[:12]
ROLES = {"marcus": "co_organizer", "priya": "financial_coordinator", "diego": "captain"}
INDEX = dict(zip(GOLFERS, ("8.4", "12.1", "15.6", "4.2", "18.9", "22.3", "10.0", "16.7", "6.8", "13.5", "20.1", "9.3")))
ORIGINS = dict(zip(GOLFERS, ("Raleigh", "Charlotte", "Raleigh", "Atlanta", "Charlotte", "Richmond", "Raleigh", "Atlanta", "Richmond", "Raleigh", "Charlotte", "Atlanta")))
PARS = [4, 5, 3, 4, 4, 4, 3, 5, 4, 4, 4, 3, 5, 4, 4, 3, 4, 5]
STROKE_INDEX = [7, 3, 17, 1, 11, 9, 15, 5, 13, 8, 2, 18, 4, 12, 10, 16, 14, 6]
GAMES = [{"key": "net", "type": "stroke", "title": "Net stroke play"}, {"key": "points", "type": "stableford", "title": "Stableford"},
         {"key": "match", "type": "match", "title": "Team match play"}, {"key": "skins", "type": "skins", "title": "Net skins"},
         {"key": "nassau", "type": "nassau", "title": "Nassau"}, {"key": "cup", "type": "team", "title": "Team best ball", "count": 2}]
TODAY = date.today()


def iso(days: int, hour: int = 12) -> str:
    return datetime.combine(TODAY + timedelta(days=days), datetime.min.time(), timezone.utc).replace(hour=hour).isoformat()


def on(days: int) -> str:
    return (TODAY + timedelta(days=days)).isoformat()


class Demo:
    def __init__(self, client: TestClient, users: dict[str, str]):
        self.client, self.users = client, users
        self.tokens = {k: create_access_token(v) for k, v in users.items()}

    def call(self, method: str, who: str, url: str, body=None, **kw):
        response = self.client.request(method, f"/api{url}", json=body, headers={"Authorization": f"Bearer {self.tokens[who]}"}, **kw)
        if response.status_code >= 300:
            raise SystemExit(f"{method} {url} as {who} failed: {response.status_code} {response.text}")
        return response.json() if response.content else None

    def post(self, who, url, body=None, **kw):
        return self.call("POST", who, url, body, **kw)

    def get(self, who, url):
        return self.call("GET", who, url)

    def trip(self, group: str, name: str, start: int, destination: str | None = None, budget: str = "1500", character: str = "",
             extra: tuple = ()) -> str:
        body = {"group_id": group, "name": name, "capacity": 12, "destination": destination, "start_date": on(start), "end_date": on(start + 3),
                "description": "Demo data. The people, courses and prices are fictional."}
        trip = self.post("olivia", "/trips", body)["id"]
        for who in (*GOLFERS[1:], *extra):
            self.post("olivia", f"/trips/{trip}/participants", {"user_id": self.users[who], "role": ROLES.get(who, "player")})
        self.move(trip, "planning")
        self.call("PUT", "olivia", f"/trips/{trip}/assumptions", {"budget_per_person": budget, "trip_character": character or None})
        for who in GOLFERS:
            self.call("PUT", who, f"/trips/{trip}/origin/me", {"origin": ORIGINS[who]})
        return trip

    def watchers(self, trip: str) -> None:
        for who, role in (("gale", "guest"), ("spencer", "spectator")):
            token = self.post("olivia", f"/trips/{trip}/invitations", {"invited_email": f"demo.{who}@example.com", "role": role})["invitation_token"]
            self.post(who, "/trips/invitations/redeem", {"token": token})

    def move(self, trip: str, *statuses: str) -> None:
        for status in statuses:
            self.call("PATCH", "olivia", f"/trips/{trip}/status", {"status": status, "reason": "Demo data"})

    def rsvp(self, trip: str, who=GOLFERS, status: str = "confirmed") -> dict[str, str]:
        for name in who:
            self.call("PATCH", name, f"/trips/{trip}/rsvp", {"status": status})
        return self.people(trip)

    def people(self, trip: str) -> dict[str, str]:
        by_user = {p["user_id"]: p["participant_id"] for p in self.get("olivia", f"/trips/{trip}/roster")}
        return {k: by_user[v] for k, v in self.users.items() if v in by_user}

    # ------------------------------------------------------------ decisions

    def decision(self, trip, title, method, options, category="destination", deadline_days=6, **extra):
        did = self.post("olivia", f"/trips/{trip}/decisions", {"title": title, "category": category, "method": method,
                                                               "deadline": iso(deadline_days, 23), "time_zone": "America/New_York", **extra})["id"]
        ids = [self.option(trip, did, *o[:2], **(o[2] if len(o) > 2 else {})) for o in options]
        self.post("olivia", f"/decisions/{did}:open")
        return did, ids

    def option(self, trip, decision, title, price, **extra):
        return self.post("olivia", f"/trips/{trip}/decision-options", {
            "decision_id": decision, "title": title, "kind": "destination", "source_name": "Demo quote", "price_amount": price,
            "price_basis": "per_person", "price_is_estimate": True, "golf_rounds": 3, **extra})["id"]

    def vote(self, decision, who, ballot, **extra):
        version = self.get(who, f"/decisions/{decision}")["options_version"]
        self.post(who, f"/decisions/{decision}/votes", {"options_version": version, "ballot": ballot, "reasons": [], **extra})

    # ------------------------------------------------------------ money

    def cost(self, trip, method="equal", values=None, participants=None, room_weights=None, **body):
        cid = self.post("priya", f"/trips/{trip}/cost-commitments", {"balance_due": on(60)} | body)["id"]
        spec = {"method": method, "values": values, "participant_ids": participants or (list(values) if values else None),
                "room_weights": room_weights or {}}
        effect = self.post("priya", f"/commitments/{cid}:allocate", spec)
        self.post("priya", f"/commitments/{cid}:allocate", {**spec, "dry_run": False, "effect_id": effect["effect_id"]})
        return cid

    def mine(self, trip, who):
        return self.get(who, f"/trips/{trip}/finance/me")["obligations"]

    def pay(self, trip, who, component=None, confirm=True, share="1", only=None):
        records = []
        for o in self.mine(trip, who):
            if (component and o["component"] != component) or float(o["balance"]) <= float(o["pending"]) or (only and only not in o["description"]):
                continue
            amount = f"{(float(o['balance']) - float(o['pending'])) * float(share):.2f}"
            p = self.post(who, f"/obligations/{o['id']}/payment-records", {
                "idempotency_key": str(uuid4()), "amount": amount, "paid_on": on(-3), "method_label": "Bank transfer", "reference": "Demo"})
            records.append(p["id"])
            if confirm:
                self.post("olivia" if who == "priya" else "priya", f"/payment-records/{p['id']}:confirm", {"action": "confirm"})
        return records

    def dispute(self, record, payer):
        self.post("priya", f"/payment-records/{record}:confirm", {"action": "reject", "reason": "Nothing has arrived at the vendor"})
        self.post(payer, f"/payment-records/{record}:confirm", {"action": "dispute", "reason": "My bank shows it was sent on Monday"})

    def room(self, trip, place, name, kind, capacity, who, people, nights=None):
        rid = self.post("olivia", f"/trips/{trip}/resources", {"kind": "room", "place": place, "name": name, "room_type": kind,
                                                               "beds": "One king" if capacity == 1 else "Two queens", "capacity": capacity})["id"]
        self.call("PUT", "olivia", f"/resources/{rid}/assignments",
                  {"assignments": [{"participant_id": people[w], "nights": (nights or {}).get(w)} for w in who]})

    def plan(self, trip, kind, title, day_, hour, place, **extra):
        self.post("olivia", f"/trips/{trip}/itinerary", {"kind": kind, "title": title, "location": place, "starts_at": iso(day_, hour),
                                                         "time_zone": "America/New_York", **extra})

    # ------------------------------------------------------------ golf

    def golf(self, trip, people, name, days, players=GOLFERS):
        course = self.post("olivia", f"/trips/{trip}/courses", {
            "name": "Fairhaven Links (sample)", "location": "Fictional", "source": "Made up for this demo", "is_synthetic": True,
            "holes": [{"number": i + 1, "par": p, "stroke_index": s} for i, (p, s) in enumerate(zip(PARS, STROKE_INDEX))],
            "tees": [{"name": "Blue", "rating": "72.4", "slope": 131, "yards": 6710}, {"name": "White", "rating": "70.1", "slope": 124, "yards": 6240}]})["id"]
        for who in players:
            self.post(who, f"/trips/{trip}/handicaps", {"index": INDEX[who], "source": "Demo", "method": "self_reported", "effective_date": on(days - 1)})
        rid = self.post("olivia", f"/trips/{trip}/rounds", {
            "name": name, "course_id": course, "play_date": on(days),
            "players": [{"participant_id": people[w], "tee": "White", "team": "AB"[i % 2], "group": i // 4 + 1} for i, w in enumerate(players)],
            "games": GAMES})["id"]
        self.post("olivia", f"/rounds/{rid}:start")
        return rid

    def scores(self, rid, scorer, players, people, holes, add=0):
        events = [{"id": str(uuid4()), "player_id": people[w], "hole": h, "parents": [], "device_seq": h, "recorded_at": datetime.now(timezone.utc).isoformat(),
                   "strokes": PARS[h - 1] + (h * 7 + GOLFERS.index(w) * 5) % 4 - (GOLFERS.index(w) in (0, 3, 6)) + add} for w in players for h in holes]
        for start in range(0, len(events), 200):
            answer = self.post(scorer, f"/rounds/{rid}/score-events:sync", {"device_id": f"demo-device-{scorer}", "events": events[start:start + 200]})
            if any(r["status"] not in ("accepted", "conflict") for r in answer["results"]):
                raise SystemExit(f"Demo scores were refused: {answer['results'][:2]}")


def sample_picture() -> bytes:
    """A drawing made here, so the demo carries no one else's photography."""
    picture = Image.new("RGB", (1200, 800), "#1e2452")
    pen = ImageDraw.Draw(picture)
    pen.ellipse((860, 90, 1040, 270), fill="#d6b46e")
    pen.ellipse((-300, 430, 900, 1100), fill="#2c5f45")
    pen.ellipse((400, 500, 1600, 1150), fill="#3d7a5a")
    pen.line((760, 300, 760, 590), fill="#fbf9f4", width=10)
    pen.polygon([(765, 300), (900, 345), (765, 390)], fill="#d6b46e")
    out = BytesIO()
    picture.save(out, "PNG")
    return out.getvalue()


def past_trip(d: Demo, group: str) -> None:
    """Closed: equal, room type and selected splits add up to exactly $12,000."""
    trip = d.trip(group, "Demo: Fairhaven 2026", -200, "Fairhaven", "1000", "Annual championship")
    decision, (best, other) = d.decision(trip, "Where should we go?", "approval", [
        ("Fairhaven", "1000.00", {"lodging": "Shared cottages", "inclusions": "Three rounds, carts", "cancellation": "Free until 60 days before"}),
        ("Cedar Ridge", "1180.00", {"lodging": "Resort rooms", "inclusions": "Two rounds, breakfast"})], deadline_days=2)
    people = d.rsvp(trip)
    for i, who in enumerate(GOLFERS):
        d.vote(decision, who, {best: True, other: i % 3 == 0}, reasons=[{"code": "price" if i % 2 else "course_quality"}])
    d.post("olivia", f"/decisions/{decision}:finalize", {"outcome_option_id": best, "rationale": "Everyone could make it, and it left room in the budget."})
    singles, sharing = GOLFERS[:4], GOLFERS[4:]
    for i, who in enumerate(singles):
        d.room(trip, "Fairhaven Cottages", f"S{i + 1}", "private", 1, [who], people)
    for i in range(4):
        d.room(trip, "Fairhaven Cottages", f"T{i + 1}", "shared", 2, sharing[i * 2:i * 2 + 2], people)
    d.cost(trip, "room_type", room_weights={"private": "7", "shared": "4"},
           vendor="Fairhaven Cottages", description="Three nights in the cottages", category="lodging", amount="6000.00")
    d.cost(trip, "selected", participants=[people[w] for w in GOLFERS[:10]],
           vendor="Fairhaven Links", description="Green fees and carts", category="golf", amount="3600.00")
    d.cost(trip, "selected", participants=[people[w] for w in GOLFERS[4:]],
           vendor="Coastal Shuttles", description="Airport shuttle", category="transport", amount="1200.00")
    d.cost(trip, vendor="The Boathouse", description="Group dinner", category="meal", amount="1200.00")
    record = d.pay(trip, "omar", confirm=False, only="dinner")[0]
    d.dispute(record, "omar")
    task = d.get("priya", f"/trips/{trip}/finance")["disputes"][0]["id"]
    d.post("olivia", f"/resolution-tasks/{task}:resolve", {"outcome": "confirm", "reason": "The restaurant found the transfer"})
    for who in GOLFERS:
        d.pay(trip, who)
    d.move(trip, "confirmed", "in_progress")
    d.plan(trip, "round", "Championship round", -198, 13, "Fairhaven Links")
    d.plan(trip, "meal", "Group dinner", -198, 23, "The Boathouse")
    rid = d.golf(trip, people, "Championship round", -198)
    for start in (0, 4, 8):  # each group of four keeps its own card
        d.scores(rid, GOLFERS[start], GOLFERS[start:start + 4], people, range(1, 19))
    d.post("olivia", f"/rounds/{rid}:finalize")
    for c in d.get("priya", f"/trips/{trip}/finance")["commitments"]:
        d.post("priya", f"/commitments/{c['id']}/vendor-payments", {"amount": c["cost"], "paid_on": on(-3), "reference": "Demo"})
    d.call("POST", "sam", f"/trips/{trip}/media", files={"file": ("demo.png", sample_picture(), "image/png")}, data={"caption": "Demo illustration"})
    photo = d.get("olivia", f"/trips/{trip}/media")[0]["id"]
    d.call("PUT", "olivia", f"/media/{photo}/selected", {"selected": True})
    d.move(trip, "completed")
    model = settings.OLLAMA_BASE_URL
    if os.environ.get("DEMO_WITH_AI") != "1":
        settings.OLLAMA_BASE_URL = "http://127.0.0.1:9"  # quick and honest: the recap then says no AI was used
    try:
        recap = d.post("olivia", f"/trips/{trip}/recaps")["id"]
    finally:
        settings.OLLAMA_BASE_URL = model
    d.post("olivia", f"/recaps/{recap}:review", {"approve": True, "organizer_note": "Same again next year?"})
    d.post("olivia", f"/trips/{trip}:reconcile-financials", {"close": True})


def live_trip(d: Demo, group: str) -> None:
    """In progress: every other split method, partial, overdue, disputed and refunded money, and a live round."""
    trip = d.trip(group, "Demo: Lake Weekend", -1, "Lake Marlowe", "1100", "Relaxed, carts", extra=("wade",))
    d.watchers(trip)
    people = d.rsvp(trip)
    d.rsvp(trip, ("wade",))  # the trip is full, so this puts Wade on the waitlist
    nights = {"ruth": 2, "ben": 2}
    for i in range(6):
        d.room(trip, "Marlowe Lodge", str(101 + i), "suite" if i == 5 else "shared", 2, GOLFERS[i * 2:i * 2 + 2], people, nights)
    d.plan(trip, "lodging", "Check in", -1, 20, "Marlowe Lodge")
    d.plan(trip, "round", "Saturday round", 0, 13, "Lake Marlowe Golf")
    d.plan(trip, "meal", "Dinner on the dock", 0, 23, "Marlowe Lodge")
    d.plan(trip, "round", "Sunday round", 1, 13, "Lake Marlowe Golf", participant_ids=[people[w] for w in GOLFERS[:8]])
    ride = d.post("olivia", f"/trips/{trip}/resources", {"kind": "ride", "place": "Raleigh", "name": "Marcus's SUV", "capacity": 4, "departs_at": iso(-1, 15)})["id"]
    d.call("PUT", "olivia", f"/resources/{ride}/assignments", {"assignments": [{"participant_id": people[w]} for w in ("marcus", "priya", "sam", "omar")]})
    for who in GOLFERS[:7]:
        d.call("PUT", who, f"/trips/{trip}/travel/me", {"arrival": {"mode": "drive", "at": iso(-1, 19), "place": ORIGINS[who]},
                                                      "departure": {"mode": "drive", "at": iso(2, 17), "place": ORIGINS[who]}})
    d.post("olivia", f"/trips/{trip}/documents", {"title": "Lodge arrival instructions", "url": "https://example.com/lodge", "note": "Sample link"})

    lodge = d.cost(trip, "nights", vendor="Marlowe Lodge", description="Lakeside rooms", category="lodging", amount="5200.00",
                   deposit_amount="1600.00", deposit_due=on(-10), balance_due=on(5), nonrefundable_after=on(4), cancellation_terms="Non-refundable after the date shown.")
    d.cost(trip, "rounds", vendor="Lake Marlowe Golf", description="Green fees and carts", category="golf", amount="2400.00", balance_due=on(3))
    d.cost(trip, "shares", values={people[w]: ("2" if w in ("marcus", "priya") else "1") for w in GOLFERS[:8]},
           vendor="Lakeside Fuel", description="Boat fuel, by shares", category="activity", amount="300.00")
    d.cost(trip, "percentage", values={people[w]: "25" for w in GOLFERS[:4]},
           vendor="Marlowe Marina", description="Pontoon hire", category="activity", amount="400.00")
    d.cost(trip, "exact", values={people["tom"]: "120.00", people["jo"]: "80.00"},
           vendor="Lodge Spa", description="Spa treatments", category="other", amount="200.00")
    d.cost(trip, vendor="Dockside Grill", description="Saturday dinner", category="meal", amount="720.00")
    d.cost(trip, "selected", participants=[people[w] for w in GOLFERS[:6]],
           vendor="Marlowe Outfitters", description="Range balls", category="golf", amount="90.00")

    for who in ("olivia", "marcus", "priya", "diego", "tom", "lena", "omar"):
        d.pay(trip, who)
    d.pay(trip, "hannah", "deposit")
    d.pay(trip, "ruth", share="0.5", only="Lakeside")
    d.pay(trip, "sam", "deposit", confirm=False)  # waiting for confirmation
    d.dispute(d.pay(trip, "ben", confirm=False, only="Saturday dinner")[0], "ben")
    # A credit after payment, then the refund that was sent for it.
    spa = next(o for o in d.mine(trip, "tom") if o["description"] == "Spa treatments")
    for kind, reason in (("cancellation_credit", "One treatment was cancelled"), ("refund", "Sent back by bank transfer")):
        d.post("priya", f"/obligations/{spa['id']}/adjustments", {"kind": kind, "amount": "40.00", "reason": reason})
    d.post("priya", f"/commitments/{lodge}/vendor-payments", {"amount": "4000.00", "paid_on": on(-2), "reference": "Demo deposit and part balance"})

    d.move(trip, "confirmed", "in_progress")
    rid = d.golf(trip, people, "Saturday round", 0)
    d.scores(rid, "olivia", GOLFERS[:4], people, range(1, 10))
    d.scores(rid, "hannah", GOLFERS[4:8], people, range(1, 10))
    d.scores(rid, "lena", GOLFERS[8:], people, range(1, 8))
    d.scores(rid, "tom", ("tom",), people, range(9, 10), add=1)  # disagrees with Hannah about hole 9


def next_trip(d: Demo, group: str) -> None:
    """Planning: the five voting methods, a late option, limits, conditions and a private note."""
    trip = d.trip(group, "Demo: Spring 2027", 120, budget="1500", character="Three rounds, walkable courses")
    d.rsvp(trip, GOLFERS[:9])
    d.rsvp(trip, ("lena",), "interested")
    d.rsvp(trip, ("ben",), "declined")
    dates = {"start_date": on(120), "end_date": on(123)}

    weekends, (w1, w2) = d.decision(trip, "Which weekend works?", "availability", [("Late April", "1400.00", dates), ("Mid May", "1500.00", {})], "itinerary")
    for i, who in enumerate(GOLFERS[:11]):
        d.vote(weekends, who, {w1: "no" if i == 7 else "yes", w2: ("yes", "maybe", "no")[i % 3]}, reasons=[{"code": "dates"}])
    d.post("olivia", f"/decisions/{weekends}:finalize", {"outcome_option_id": w1, "rationale": "Ten of eleven can make late April."})

    lodging, (l1, l2) = d.decision(trip, "What kind of lodging?", "single", [("Golf villas", "380.00", {"kind": "lodging"}), ("Harbor hotel", "460.00", {"kind": "lodging"})], "lodging")
    for i, who in enumerate(GOLFERS[:8]):
        d.vote(lodging, who, {l1: i != 5 and i != 6, l2: i in (5, 6)}, reasons=[{"code": "room"}])
    d.post("olivia", f"/decisions/{lodging}:close")

    courses, (c1, c2, c3) = d.decision(trip, "Which course should anchor the trip?", "score", [
        ("The Dunes", "210.00", {"kind": "course"}), ("Pine Barrens", "165.00", {"kind": "course"}), ("Cliffside", "240.00", {"kind": "course"})], "course", reveal="live")
    for i, who in enumerate(GOLFERS[:7]):
        d.vote(courses, who, {c1: 3 + i % 3, c2: 4 - i % 2, c3: 2 + i % 4}, reasons=[{"code": "course_quality", "option_id": c1}])

    where, (a, b, c) = d.decision(trip, "Where should we go this spring?", "ranked", [
        ("Desert Mesa", "1480.00", {"lodging": "Resort casitas", "travel_minutes": 290, "inclusions": "Three rounds, breakfast", "cancellation": "Free until 30 days before", **dates}),
        ("Sandhill Pines", "1210.00", {"lodging": "Golf villas", "travel_minutes": 150, "inclusions": "Three rounds, carts", **dates}),
        ("Harbor Point", "1390.00", {"lodging": "Harbor inn", "travel_minutes": 205, "loyalty_benefits": "Fourth night half price", **dates})],
        description="Three real contenders. Rank them, and say if anything would stop you coming.")
    for who, order in (("marcus", (b, a, c)), ("tom", (a, b, c)), ("diego", (c, b, a)), ("sam", (b, c, a))):
        d.vote(where, who, {o: i + 1 for i, o in enumerate(order)}, reasons=[{"code": "travel_time"}])
    late = d.option(trip, where, "Cedar Falls", "1150.00", lodging="Lake cabins", travel_minutes=180, inclusions="Two rounds, dinner", **dates,
                    late_action="reopen", new_deadline=iso(8, 23), justification="A better offer arrived after voting opened")
    d.vote(where, "marcus", {b: 1, late: 2, a: 3}, reasons=[{"code": "price", "option_id": b}])
    d.vote(where, "priya", {b: 1, c: 2}, reasons=[{"code": "price"}], constraints=[{"kind": "budget", "detail": "I need to stay under $1,400"}])
    d.vote(where, "jo", {late: 1, b: 2}, conditions=[{"option_id": c, "acceptable_if": "we get a direct flight", "max_price": "1400.00"}],
           note="I would rather not say why, but I cannot do long drives.", note_visibility="organizer")


def extras(d: Demo, db, group: str) -> None:
    d.call("PUT", "olivia", f"/groups/{group}/house-rules", {"house_rules": "Winner buys the first round.\nPairings rotate every day.\nNo mulligans on the first tee."})
    for who, items in (("jo", [{"key": "travel", "value": "Short drives only"}]), ("priya", [{"key": "budget", "value": "About $1,400"}, {"key": "room", "value": "Ground floor"}])):
        d.call("PUT", who, "/preferences/me", {"consent": True, "share_with_golftrip": who == "priya", "items": items})
    # A delivery that failed, so the operations screen has something real to act on. Addressed to nobody outside the demo.
    db.add(OutboxEvent(topic="email", payload={"to": "demo.ben@example.com", "subject": "Demo", "body": "Demo"}, attempts=MAX_ATTEMPTS, last_error="ConnectionError"))
    db.commit()


def main() -> int:
    logging.disable(logging.INFO)
    if settings.APP_ENV.lower().startswith("prod"):
        print("Demo data is never added in production.")
        return 1
    password = os.environ.get("DEMO_PASSWORD")
    if not password or len(password) < 12:
        print("Set DEMO_PASSWORD to at least 12 characters. scripts/dev.py seed does this for you.")
        return 1
    with SessionLocal() as db:
        existing = db.scalars(select(User).where(User.email.like("demo.%@example.com"))).all()
        if existing:
            # Demo accounts always take the current password, so changing it retires the old one.
            hashed = hash_password(password)
            for user in existing:
                user.password_hash = hashed
            db.execute(delete(RefreshSession).where(RefreshSession.user_id.in_([u.id for u in existing])))
            db.commit()
            if db.scalar(select(Group.id).where(or_(Group.name.like("Demo:%"), Group.name == "Demo Saturday Regulars"), Group.is_active.is_(False))):
                print("Note: the built-in 'Demo' sample group was deactivated, so only its sample trips are hidden. "
                      "Other groups and trips are not affected.")
            print("Demo data is already here. Only the passwords of the demo accounts were refreshed.")
            if any(u.email == "demo.olivia.morgan@example.com" for u in existing):
                print("Scottsdale demonstration (Elite Golf Club): sign in as demo.olivia.morgan@example.com.")
        else:
            users = {k: User(email=f"demo.{k}@example.com", password_hash=hash_password(password), first_name=f, last_name=last,
                             platform_role="operations" if k == "sofia" else None,
                             time_zone="America/New_York", is_active=True, is_email_verified=True) for k, (f, last) in PEOPLE.items()}
            db.add_all(users.values())
            db.commit()
            demo = Demo(TestClient(app), {k: str(u.id) for k, u in users.items()})
            group = demo.post("olivia", "/groups", {"name": "Demo Saturday Regulars", "description": "Fictional golfers for the product demo."})["id"]
            for who in (*GOLFERS[1:], "wade"):
                demo.post("olivia", f"/groups/{group}/members", {"email": f"demo.{who}@example.com", "role": "player"})
            past_trip(demo, group)
            live_trip(demo, group)
            next_trip(demo, group)
            extras(demo, db, group)
            print("Added three demo trips.")
    print("Sign in as demo.olivia (organizer), demo.priya (money), demo.diego (captain), demo.jo (golfer), demo.gale (guest), "
          "demo.spencer (spectator) or demo.sofia (operations), all @example.com.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
