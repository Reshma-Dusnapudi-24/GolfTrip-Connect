"""The client demonstration: Elite Golf Club and "Scottsdale Golf Getaway 2027", twice.

One trip is taken from invitation to a closed archive, a second copy is left in planning for live demonstration.
Everything goes through the real API, so every total, vote result, balance, score and permission is worked out
by the application. All people, places, prices and courses are made up; photographs are illustrative.

    python scripts/dev.py run python scripts/seed_scottsdale.py <database>

Run it after `dev.py demo <database>` has built the database once. It only adds rows and never changes anything
it did not create. Running it again adds nothing: each finished trip is recognised and left alone.
"""

import logging
import os
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

if len(sys.argv) != 2 or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", sys.argv[1]):
    raise SystemExit("usage: seed_scottsdale.py <database>")
os.environ["POSTGRES_DB"] = sys.argv[1]
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.config import settings  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.database.models import User  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.demo.seed import Demo  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.notifications.models import OutboxEvent  # noqa: E402

GROUP = "Elite Golf Club"
DONE, LIVE = "Scottsdale Golf Getaway 2027", "Scottsdale Golf Getaway 2027 (Planning Copy)"
MARKER = "Presenter notes for this planning copy"
START, END, ZONE = "2027-03-15", "2027-03-18", "America/Phoenix"
RESORT = "Saguaro Vista Resort"
AIRPORT = "Phoenix Sky Harbor Airport"

# key: first name, last name, handicap index, home city, airline city code
GOLFERS = {
    "olivia": ("Olivia", "Morgan", "8.4", "Chicago", "ORD"), "alex": ("Alex", "Carter", "12.1", "Denver", "DEN"),
    "emma": ("Emma", "Wilson", "15.6", "Seattle", "SEA"), "james": ("James", "Anderson", "4.2", "Dallas", "DFW"),
    "michael": ("Michael", "Brooks", "18.9", "Chicago", "ORD"), "sarah": ("Sarah", "Mitchell", "22.3", "Boston", "BOS"),
    "david": ("David", "Chen", "10.0", "San Francisco", "SFO"), "priya": ("Priya", "Raman", "16.7", "Austin", "AUS"),
    "daniel": ("Daniel", "Foster", "6.8", "Atlanta", "ATL"), "laura": ("Laura", "Bennett", "13.5", "Minneapolis", "MSP"),
    "robert": ("Robert", "Hayes", "20.1", "Denver", "DEN"), "nina": ("Nina", "Alvarez", "9.3", "Dallas", "DFW"),
}
OTHERS = {"sophie": ("Sophie", "Turner"), "gary": ("Gary", "Palmer")}  # a spectator and a non-playing guest
ROLES = {"alex": "co_organizer", "emma": "financial_coordinator", "james": "captain"}
KEYS = list(GOLFERS)
PARS = [4, 5, 3, 4, 4, 4, 3, 5, 4, 4, 4, 3, 5, 4, 4, 3, 4, 5]
STROKE_INDEX = [7, 3, 17, 1, 11, 9, 15, 5, 13, 8, 2, 18, 4, 12, 10, 16, 14, 6]
COSTS = (  # vendor, description, category, total, deposit, split
    (RESORT, "Three nights, six double-occupancy rooms", "lodging", "6000.00", "1500.00", "room_type"),
    ("Saguaro Ridge Golf Club", "Three rounds with carts and range balls", "golf", "3600.00", "900.00", "rounds"),
    ("Desert Wheels Transport", "Airport and course transport, three vehicles", "transport", "1200.00", "300.00", "selected"),
    ("Mesa Table Catering", "Group breakfasts, lunches and dinners", "meal", "1200.00", "0", "equal"),
)


def email(who: str) -> str:
    return f"demo.{who}.{(GOLFERS.get(who) or OTHERS[who])[1].lower()}@example.com"


def now() -> datetime:
    return datetime.now(timezone.utc)


def ago(days: int) -> str:
    return (now().date() - timedelta(days=days)).isoformat()


def ahead(days: int) -> str:
    return (now() + timedelta(days=days)).isoformat()


def at(day: int, hour: int, minute: int = 0) -> str:
    """A Phoenix time on trip day 1 to 4."""
    return f"2027-03-{14 + day}T{hour:02d}:{minute:02d}:00-07:00"


# ------------------------------------------------------------------ accounts and group

def accounts(client: TestClient) -> dict[str, str]:
    """Registers anyone missing, then confirms the address from the mock email, as a person would."""
    password, ids = os.environ["DEMO_PASSWORD"], {}
    for who in (*GOLFERS, *OTHERS):
        first, last = (GOLFERS.get(who) or OTHERS[who])[:2]
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.email == email(who)))
        if user is None:
            made = client.post("/api/auth/register", json={"email": email(who), "password": password, "first_name": first,
                                                           "last_name": last, "time_zone": ZONE})
            if made.status_code >= 300:
                raise SystemExit(f"Could not register {email(who)}: {made.text}")
            with SessionLocal() as db:
                for event in db.scalars(select(OutboxEvent).where(OutboxEvent.topic == "email").order_by(OutboxEvent.created_at.desc())):
                    token = re.search(r"#token=([A-Za-z0-9._~-]+)", event.payload.get("body", ""))
                    if event.payload.get("to") == email(who) and token:
                        client.post("/api/auth/verify-email", json={"token": token.group(1)}).raise_for_status()
                        break
                user = db.scalar(select(User).where(User.email == email(who)))
        ids[who] = str(user.id)
    return ids


class Club(Demo):
    def __init__(self, client, ids):
        super().__init__(client, ids)
        self.tokens = {k: create_access_token(v) for k, v in ids.items()}

    def move(self, trip: str, status: str, reason: str):
        self.call("PATCH", "olivia", f"/trips/{trip}/status", {"status": status, "reason": reason})

    def group(self) -> str:
        found = next((g["id"] for g in self.get("olivia", "/groups")["items"] if g["name"] == GROUP), None)
        group = found or self.post("olivia", "/groups", {
            "name": GROUP, "description": "Twelve friends who take one golf trip every spring. Synthetic demonstration data."})["id"]
        have = {m["user_id"] for m in self.get("olivia", f"/groups/{group}/members")["items"]}
        for who in KEYS[1:]:
            if self.users[who] not in have:
                self.post("olivia", f"/groups/{group}/members", {
                    "email": email(who), "role": "co_organizer" if who == "alex" else "player"})
        if not found:
            self.call("PUT", "olivia", f"/groups/{group}/house-rules", {"house_rules": "\n".join((
                "Play ready golf and keep pace with the group ahead.", "Pairings rotate every round; the captain posts them the night before.",
                "No mulligans on the first tee.", "Scores are entered hole by hole by each group's scorer.",
                "Winner of the day buys the first round of drinks.", "Cancellations inside 30 days still pay their share of booked costs."))})
            self.preferences()
        return group

    def preferences(self):
        rooms = ("Ground floor", "Near the lifts", "Quiet side", "Early riser roommate")
        for i, (who, (_, _, index, city, code)) in enumerate(GOLFERS.items()):
            self.call("PUT", who, "/preferences/me", {"consent": True, "share_with_golftrip": who in ("emma", "daniel"), "items": [
                {"key": "home_airport", "value": f"{code} ({city})"},
                {"key": "budget", "value": ("About $1,000 per person", "Up to $1,200", "Keep it near $950")[i % 3]},
                {"key": "room", "value": rooms[i % 4]},
                {"key": "course_quality", "value": ("Desert courses with views", "Well kept greens", "Walkable layouts")[i % 3]},
                {"key": "difficulty", "value": "Challenging" if float(index) < 10 else "Friendly from the white tees"},
                {"key": "dining", "value": ("Southwestern food", "One vegetarian option", "Steakhouse night")[i % 3]}]})

    # -------------------------------------------------------------- trips and people

    def new_trip(self, group: str, name: str, description: str) -> str:
        trip = self.post("olivia", "/trips", {"group_id": group, "name": name, "description": description, "capacity": 12,
                                              "destination": "Scottsdale, Arizona, USA", "start_date": START, "end_date": END})["id"]
        for who in KEYS[1:]:
            self.post("olivia", f"/trips/{trip}/participants", {"user_id": self.users[who], "role": ROLES.get(who, "player")})
        self.move(trip, "planning", "Invitations are out and planning has started")
        self.call("PUT", "olivia", f"/trips/{trip}/assumptions", {
            "budget_per_person": "1000.00", "trip_character": "Desert golf, three rounds, relaxed evenings",
            "proposed_origins": "Chicago, Dallas, Denver, Boston and five other cities"})
        for who, values in GOLFERS.items():
            self.call("PUT", who, f"/trips/{trip}/origin/me", {"origin": values[3]})
        return trip

    def invite(self, trip: str, who: str, role: str, redeem: bool = True):
        token = self.post("olivia", f"/trips/{trip}/invitations", {"invited_email": email(who), "role": role, "expires_in_hours": 168})["invitation_token"]
        if redeem:
            self.post(who, "/trips/invitations/redeem", {"token": token})

    def seats(self, trip: str) -> dict[str, str]:
        by_user = {p["user_id"]: p["participant_id"] for p in self.get("olivia", f"/trips/{trip}/roster")}
        return {k: by_user[v] for k, v in self.users.items() if v in by_user}

    def rsvp(self, trip: str, who: str, status: str, reason: str | None = None):
        self.call("PATCH", who, f"/trips/{trip}/rsvp", {"status": status, "reason": reason})

    # -------------------------------------------------------------- decisions

    def ask(self, trip: str, title: str, method: str, category: str, description: str, options: list[dict], offer: str | None = None, **extra):
        did = self.post("olivia", f"/trips/{trip}/decisions", {
            "title": title, "method": method, "category": category, "description": description,
            "deadline": ahead(21), "time_zone": ZONE, **extra})["id"]
        ids = []
        for option in options:
            body = {"decision_id": did, "kind": category, "source_name": "Sample quote prepared for this demonstration",
                    "source_url": "https://example.com/quote", "source_checked_at": now().isoformat(), "expires_at": ahead(60),
                    "price_basis": "per_person", "price_is_estimate": True, **option}
            ids.append(self.post("olivia", f"/trips/{trip}/decision-options", body)["id"])
        if offer:  # from the mock package supplier, added like any other option
            ids.append(self.post("olivia", f"/trips/{trip}/golftrip-offers/{offer}:add", {"decision_id": did})["id"])
        self.post("olivia", f"/decisions/{did}:open")
        return did, ids

    def vote(self, decision: str, who: str, ballot: dict, **extra):
        version = self.get(who, f"/decisions/{decision}")["options_version"]
        self.post(who, f"/decisions/{decision}/votes", {"options_version": version, "ballot": ballot, "reasons": [], **extra})

    def settle(self, decision: str, option: str, rationale: str, apply: bool = False):
        self.post("olivia", f"/decisions/{decision}:finalize", {"outcome_option_id": option, "rationale": rationale, "apply_to_trip": apply})

    def dates_vote(self, trip: str, voters) -> tuple[str, list[str]]:
        did, ids = self.ask(trip, "Which March dates work best?", "availability", "itinerary", "Mark every date you can make.", [
            {"title": "March 8 to 11", "price_amount": "1040.00", "start_date": "2027-03-08", "end_date": "2027-03-11"},
            {"title": "March 15 to 18", "price_amount": "1000.00", "start_date": START, "end_date": END},
            {"title": "March 22 to 25", "price_amount": "1090.00", "start_date": "2027-03-22", "end_date": "2027-03-25"}])
        for i, who in enumerate(voters):
            self.vote(did, who, {ids[0]: ("yes", "no", "maybe")[i % 3], ids[1]: "maybe" if i == 7 else "yes", ids[2]: ("no", "maybe", "no", "yes")[i % 4]},
                      reasons=[{"code": "dates"}])
        return did, ids

    def lodging_vote(self, trip: str, voters) -> tuple[str, list[str]]:
        did, ids = self.ask(trip, "Where should we stay?", "single", "lodging", "Pick one. Three nights, two to a room.", [
            {"title": f"{RESORT}, casitas", "price_amount": "500.00", "lodging": "Six double rooms on the fairway", "inclusions": "Breakfast, pool, range access",
             "exclusions": "Resort incidentals", "cancellation": "Free until 45 days before"},
            {"title": "Old Town Golf Villas", "price_amount": "465.00", "lodging": "Three villas, shared", "inclusions": "Kitchen, parking", "travel_minutes": 25},
            {"title": "Downtown Scottsdale Hotel", "price_amount": "540.00", "lodging": "Hotel rooms", "inclusions": "Late checkout", "travel_minutes": 30}])
        for i, who in enumerate(voters):
            pick = 1 if i in (4, 9) else 2 if i == 6 else 0
            self.vote(did, who, {ids[pick]: True}, reasons=[{"code": "room" if i % 2 else "amenities", "option_id": ids[pick]}])
        return did, ids

    def package_vote(self, trip: str, voters) -> tuple[str, list[str]]:
        did, ids = self.ask(trip, "Which golf packages would you accept?", "approval", "package", "Tick every package you would be happy with.", [
            {"title": "Scottsdale three-round package", "price_amount": "300.00", "golf_rounds": 3, "inclusions": "Three rounds, carts, range balls",
             "exclusions": "Caddie fees, club rental", "cancellation": "Free until 30 days before", "loyalty_benefits": "Fourth round half price"},
            {"title": "Desert two-round saver", "price_amount": "230.00", "golf_rounds": 2, "inclusions": "Two rounds, shared carts", "exclusions": "Range balls"}], offer="mock-desert")
        self.post("daniel", f"/trips/{trip}/golftrip-offers/mock-desert:interested")
        for i, who in enumerate(voters):
            ballot = {ids[0]: i != 10, ids[1]: i % 3 == 0, ids[2]: i % 5 == 0}
            self.vote(did, who, ballot, reasons=[{"code": "price" if i % 2 else "course_quality", "option_id": ids[0]}])
        return did, ids

    def course_vote(self, trip: str, voters, **extra) -> tuple[str, list[str]]:
        did, ids = self.ask(trip, "Rate the courses for the championship round", "score", "course", "Score each course from 1 to 5.", [
            {"title": "Saguaro Ridge", "price_amount": "115.00", "golf_rounds": 1, "inclusions": "Cart and range", "travel_minutes": 15},
            {"title": "Camelback Wash", "price_amount": "99.00", "golf_rounds": 1, "inclusions": "Cart", "travel_minutes": 22},
            {"title": "McDowell Canyon", "price_amount": "140.00", "golf_rounds": 1, "inclusions": "Cart, lunch", "travel_minutes": 35}], **extra)
        for i, who in enumerate(voters):
            self.vote(did, who, {ids[0]: 4 + i % 2, ids[1]: 3 + (i % 3 == 0), ids[2]: 2 + i % 3}, reasons=[{"code": "course_quality", "option_id": ids[0]}])
        return did, ids

    def destination_vote(self, trip: str, voters) -> tuple[str, list[str]]:
        dates = {"start_date": START, "end_date": END}
        did, ids = self.ask(trip, "Where should Elite Golf Club play in March?", "ranked", "destination",
                            "Rank the destinations and say if anything would stop you coming.", [
            {"title": "Scottsdale, Arizona, USA", "price_amount": "1000.00", "lodging": RESORT, "inclusions": "Three rounds, lodging, transport, meals",
             "travel_minutes": 230, "golf_rounds": 3, "cancellation": "Free until 45 days before", "loyalty_benefits": "Fourth night half price", **dates},
            {"title": "Palm Springs, California", "price_amount": "960.00", "lodging": "Resort villas", "inclusions": "Three rounds, carts", "travel_minutes": 260, "golf_rounds": 3, **dates},
            {"title": "Pinehurst, North Carolina", "price_amount": "1180.00", "lodging": "Village inn", "inclusions": "Three rounds, breakfast", "travel_minutes": 190, "golf_rounds": 3, **dates}])
        suggestion = self.post("priya", f"/decisions/{did}/suggestions", {
            "title": "Tucson, Arizona", "kind": "destination", "source_name": "Suggested by a golfer", "price_amount": "890.00",
            "price_basis": "per_person", "golf_rounds": 3, "lodging": "Foothills lodge", "travel_minutes": 280})["id"]
        self.post("olivia", f"/option-suggestions/{suggestion}:approve", {
            "late_action": "justify", "justification": "Added before any ballot was counted, at a golfer's request"})
        ids.append(next(o["id"] for o in self.get("olivia", f"/decisions/{did}")["options"] if o["title"] == "Tucson, Arizona"))
        scottsdale, palm, pinehurst, tucson = ids
        for i, who in enumerate(voters):
            order = (pinehurst, scottsdale, palm, tucson) if i in (3, 8) else (palm, scottsdale, tucson, pinehurst) if i == 10 else (scottsdale, palm, pinehurst, tucson)
            extra = {"reasons": [{"code": ("course_quality", "price", "direct_flight", "dining")[i % 4], "option_id": order[0]}]}
            if who == "emma":
                extra["constraints"] = [{"kind": "budget", "detail": "My share needs to stay at or under $1,100"}]
                extra["conditions"] = [{"option_id": pinehurst, "acceptable_if": "flights are direct", "max_price": "1100.00"}]
            if who == "robert":
                extra["constraints"] = [{"kind": "mobility", "detail": "I need a cart on every round"}]
            if who == "sarah":
                extra |= {"note": "I would prefer a short drive from the airport because of an early flight home.", "note_visibility": "organizer"}
            self.vote(did, who, {option: rank + 1 for rank, option in enumerate(order)}, **extra)
        return did, ids

    # -------------------------------------------------------------- plan

    def itinerary(self, trip: str, seats: dict[str, str], full: bool = True):
        plan = [
            (1, "travel", "Arrivals at Sky Harbor", AIRPORT, (10, 0), (12, 30), "Meet at Terminal 4 baggage claim."),
            (1, "travel", "Group transfer to the resort", AIRPORT, (13, 0), (13, 45), "Three vehicles; see Rooms and rides."),
            (1, "lodging", "Check in", RESORT, (15, 0), (15, 45), "Rooms 101 to 106."),
            (1, "activity", "Range warm-up", "Saguaro Ridge Golf Club", (16, 30), (18, 0), None),
            (1, "meal", "Welcome dinner", f"{RESORT} patio", (19, 0), (21, 0), "Pairings for round one are posted."),
            (2, "meal", "Breakfast", RESORT, (6, 45), (7, 30), None),
            (2, "round", "Round one: stroke play, Stableford and skins", "Saguaro Ridge Golf Club", (8, 30), (13, 0), "White tees. Three groups of four."),
            (2, "activity", "Old Town Scottsdale", "Old Town", (16, 0), (18, 30), "Optional."),
            (2, "meal", "Southwestern dinner", "Mesa Table", (19, 0), (21, 0), None),
            (3, "round", "Round two: match play and Nassau", "Saguaro Ridge Golf Club", (8, 0), (12, 30), "Team A against Team B."),
            (3, "meal", "Lunch at the turn house", "Saguaro Ridge Golf Club", (12, 45), (14, 0), None),
            (3, "activity", "Sonoran desert jeep tour", "McDowell Sonoran Preserve", (15, 30), (18, 0), "Eight places."),
            (3, "meal", "Team dinner and prize putting", f"{RESORT} lawn", (19, 0), (21, 30), None),
            (4, "meal", "Farewell breakfast", RESORT, (6, 30), (7, 15), None),
            (4, "round", "Round three: team best ball championship", "Saguaro Ridge Golf Club", (7, 30), (12, 0), "Champions are announced at the 18th."),
            (4, "lodging", "Check out", RESORT, (12, 30), (13, 0), "Bags to the lobby before the round."),
            (4, "travel", "Departure transfers", AIRPORT, (13, 30), (14, 15), "Leaves promptly."),
        ]
        for day, kind, title, place, begin, end, notes in (plan if full else plan[:13]):
            body = {"kind": kind, "title": title, "location": place, "starts_at": at(day, *begin), "ends_at": at(day, *end), "time_zone": ZONE, "notes": notes}
            if title == "Sonoran desert jeep tour":
                body["participant_ids"] = [seats[w] for w in KEYS[:8]]
            made = self.post("olivia", f"/trips/{trip}/itinerary", body)
            if title == "Welcome dinner":  # one change, so the item has a history
                self.call("PUT", "alex", f"/itinerary/{made['id']}", {**body, "notes": "Moved to the patio. Pairings for round one are posted.",
                                                                     "version": made.get("version", 1)})

    def rooms_and_rides(self, trip: str, seats: dict[str, str], golfers: list[str], rides_to_fill: int = 3):
        for n in range(6):
            room = self.post("olivia", f"/trips/{trip}/resources", {"kind": "room", "place": RESORT, "name": str(101 + n),
                                                                    "room_type": "shared", "beds": "Two queens", "capacity": 2})["id"]
            sharing = golfers[n * 2:n * 2 + 2]
            if sharing:
                self.call("PUT", "olivia", f"/resources/{room}/assignments", {"assignments": [{"participant_id": seats[w], "nights": 3} for w in sharing]})
        for n, name in enumerate(("Shuttle van A", "Shuttle van B", "Captain's SUV")):
            ride = self.post("olivia", f"/trips/{trip}/resources", {"kind": "ride", "place": AIRPORT, "name": name, "capacity": 4, "departs_at": at(1, 13)})["id"]
            if n < rides_to_fill:
                self.call("PUT", "olivia", f"/resources/{ride}/assignments", {"assignments": [{"participant_id": seats[w]} for w in golfers[n * 4:n * 4 + 4]]})

    def travel(self, trip: str, golfers):
        requests = ("Ground floor room if possible", None, "Sharing with a fellow early riser", None)
        for i, who in enumerate(golfers):
            code = GOLFERS[who][4]
            self.call("PUT", who, f"/trips/{trip}/travel/me", {
                "arrival": {"mode": "flight", "at": at(1, 10 + i % 3, (i * 7) % 60), "place": AIRPORT, "detail": f"Sample flight {code}-PHX {210 + i}"},
                "departure": {"mode": "flight", "at": at(4, 16 + i % 3, (i * 11) % 60), "place": AIRPORT, "detail": f"Sample flight PHX-{code} {640 + i}"},
                "room_request": requests[i % 4], "ride_request": "Space for golf clubs" if i % 3 == 0 else None})

    def documents(self, trip: str, items):
        for title, path, note in items:
            self.post("olivia", f"/trips/{trip}/documents", {"title": title, "url": f"https://example.com/{path}", "note": note})

    # -------------------------------------------------------------- money

    def cost(self, trip: str, row, deposit_due: str, status: str = "committed") -> str:
        vendor, description, category, total, deposit, method = row
        body = {"vendor": vendor, "description": description, "category": category, "amount": total, "status": status,
                "deposit_amount": deposit if status == "committed" else "0", "balance_due": "2027-02-15",
                "cancellation_terms": "Sample terms: refundable until 45 days before arrival", "nonrefundable_after": "2027-02-28"}
        if body["deposit_amount"] != "0":
            body["deposit_due"] = deposit_due
        return self.post("emma", f"/trips/{trip}/cost-commitments", body)["id"]

    def split(self, commitment: str, method: str, seats: dict[str, str], golfers):
        spec = {"method": method, "room_weights": {"shared": "1"} if method == "room_type" else {},
                "participant_ids": [seats[w] for w in golfers] if method == "selected" else None}
        effect = self.post("emma", f"/commitments/{commitment}:allocate", spec)
        self.post("emma", f"/commitments/{commitment}:allocate", {**spec, "dry_run": False, "effect_id": effect["effect_id"]})

    def mine(self, trip: str, who: str) -> list[dict]:
        return self.get(who, f"/trips/{trip}/finance/me")["obligations"]

    def record(self, who: str, obligation: dict, days_ago: int, amount: str | None = None) -> str:
        return self.post(who, f"/obligations/{obligation['id']}/payment-records", {
            "idempotency_key": str(uuid4()), "amount": amount or obligation["payable"], "paid_on": ago(days_ago),
            "method_label": ("Bank transfer", "Peer payment app", "Check")[len(who) % 3], "reference": f"SAMPLE-{who.upper()}"})["id"]

    def decide_payment(self, record: str, payer: str, action: str, reason: str | None = None, by: str | None = None):
        self.post(by or ("olivia" if payer == "emma" else "emma"), f"/payment-records/{record}:confirm", {"action": action, "reason": reason})

    def pay(self, trip: str, who: str, days_ago: int, component: str | None = None):
        for o in self.mine(trip, who):
            if (component is None or o["component"] == component) and float(o["payable"]) > 0:
                self.decide_payment(self.record(who, o, days_ago), who, "confirm")

    # -------------------------------------------------------------- golf

    def course(self, trip: str) -> str:
        return self.post("olivia", f"/trips/{trip}/courses", {
            "name": "Saguaro Ridge (synthetic course)", "location": "Scottsdale, Arizona", "source": "Made-up scorecard for this demonstration",
            "is_synthetic": True, "holes": [{"number": i + 1, "par": p, "stroke_index": s} for i, (p, s) in enumerate(zip(PARS, STROKE_INDEX))],
            "tees": [{"name": "Blue", "rating": "72.6", "slope": 132, "yards": 6730}, {"name": "White", "rating": "70.3", "slope": 124, "yards": 6260},
                     {"name": "Gold", "rating": "68.1", "slope": 117, "yards": 5740}]})["id"]

    def handicaps(self, trip: str, golfers):
        for who in golfers:
            self.post(who, f"/trips/{trip}/handicaps", {"index": GOLFERS[who][2], "source": "Club card (sample)", "method": "self_reported", "effective_date": ago(1)})

    def round(self, trip: str, course: str, seats, golfers, name: str, day: int, games: list[dict]) -> str:
        return self.post("olivia", f"/trips/{trip}/rounds", {
            "name": name, "course_id": course, "play_date": at(day, 8)[:10],
            "players": [{"participant_id": seats[w], "tee": "White", "team": "AB"[i % 2], "group": i // 4 + 1} for i, w in enumerate(golfers)],
            "games": games})["id"]

    def card(self, who: str, number: int) -> list[int]:
        """A believable card: the golfer's handicap spread over 18 holes with some good and bad luck."""
        luck = random.Random(f"{number}-{who}")
        extra = float(GOLFERS[who][2]) / 18
        return [max(par - 1, par + int(extra + luck.random()) + luck.choice((-1, 0, 0, 0, 0, 1))) for par in PARS]

    def sync(self, round_id: str, scorer: str, events: list[dict], device: str | None = None):
        answer = self.post(scorer, f"/rounds/{round_id}/score-events:sync", {"device_id": device or f"phone-{scorer}-scorecard", "events": events})
        refused = [r for r in answer["results"] if r["status"] == "rejected"]
        if refused:
            raise SystemExit(f"Scores were refused: {refused[:2]}")

    def play(self, round_id: str, number: int, seats, golfers):
        cards = {w: self.card(w, number) for w in golfers}
        recorded = now() - timedelta(hours=5)

        def event(who, hole, strokes, parents=()):
            return {"id": str(uuid4()), "player_id": seats[who], "hole": hole, "strokes": strokes, "parents": list(parents),
                    "device_seq": hole, "recorded_at": (recorded + timedelta(minutes=13 * hole)).isoformat()}

        first: dict = {}
        for g, scorer in enumerate((golfers[0], golfers[4], golfers[8])):
            foursome = golfers[g * 4:g * 4 + 4]
            front = [event(w, h, cards[w][h - 1]) for h in range(1, 10) for w in foursome]
            back = [event(w, h, cards[w][h - 1]) for h in range(10, 19) for w in foursome]
            first |= {(e["player_id"], e["hole"]): e["id"] for e in front + back}
            self.sync(round_id, scorer, front)
            self.sync(round_id, scorer, back)  # recorded on the course without signal, sent afterwards
            if g == 2:
                self.sync(round_id, scorer, back)  # the phone retries after a lost reply: nothing is doubled
        if number == 1:
            fixed = golfers[2]  # a scorer corrects a mistake: the first entry stays in the history
            self.sync(round_id, golfers[0], [event(fixed, 4, cards[fixed][3] + 1, [first[(seats[fixed], 4)]])])
            clash = golfers[5]  # a second device disagrees about hole 9, and the organizer settles it
            self.sync(round_id, "olivia", [event(clash, 9, cards[clash][8] + 1)], device="olivia-backup-phone")
            conflicts = self.get("olivia", f"/rounds/{round_id}")["conflicts"]
            for c in conflicts:
                self.post("olivia", f"/score-conflicts/{c['id']}:resolve", {
                    "strokes": cards[clash][8], "reason": "Checked against the signed paper card: the group scorer was right"})
        self.post("olivia", f"/rounds/{round_id}:finalize")


GAMES_ONE = [{"key": "stroke", "type": "stroke", "title": "Net stroke play", "tie": "countback"},
             {"key": "stableford", "type": "stableford", "title": "Stableford"}, {"key": "skins", "type": "skins", "title": "Net skins"}]
GAMES_TWO = [{"key": "match", "type": "match", "title": "Team match play"}, {"key": "nassau", "type": "nassau", "title": "Team Nassau"},
             {"key": "stableford", "type": "stableford", "title": "Stableford"}]
GAMES_THREE = [{"key": "team", "type": "team", "title": "Team best two balls", "count": 2},
               {"key": "stroke", "type": "stroke", "title": "Championship net stroke play", "tie": "countback"}]
PHOTOS = (("desert", "olivia", "Illustrative photo: desert fairways under the mountains"),
          ("evening", "james", "Illustrative photo: evening sky over the last hole"),
          ("resort", "emma", "Illustrative photo: the patio before the welcome dinner"),
          ("dawn", "david", "Illustrative photo: an early start on day two"))


def photos(club: Club, trip: str, chosen):
    for name, who, caption in chosen:
        data = (ROOT / "frontend/src/assets/photos" / f"{name}.webp").read_bytes()
        club.call("POST", who, f"/trips/{trip}/media", files={"file": (f"{name}.webp", data, "image/webp")}, data={"caption": caption})
    for item in club.get("olivia", f"/trips/{trip}/media"):
        club.call("PUT", "olivia", f"/media/{item['id']}/selected", {"selected": True})


# ------------------------------------------------------------------ the completed trip

def completed(club: Club, group: str):
    trip = club.new_trip(group, DONE, "COMPLETED EXAMPLE. Review the whole journey from the first vote to the closed archive. "
                                      "Synthetic demonstration data: the people, courses and prices are fictional.")
    club.invite(trip, "sophie", "spectator")
    club.invite(trip, "gary", "guest")
    club.rsvp(trip, "gary", "declined", "Cannot travel this year; following from home")
    for who in ("michael", "robert"):
        club.rsvp(trip, who, "interested", "Checking the dates with work")
    for who in KEYS:
        club.rsvp(trip, who, "confirmed", "In for all four days")
    seats = club.seats(trip)

    dates, d = club.dates_vote(trip, KEYS)
    club.settle(dates, d[1], "March 15 to 18 works for all twelve golfers.")
    where, w = club.destination_vote(trip, KEYS)
    for item in club.get("olivia", f"/decisions/{where}")["organizer"]["constraints"]:
        if not item["resolved"]:
            club.post("olivia", f"/decisions/{where}/constraints/{item['id']}:resolve", {"reason": "Covered: the budget is $1,000 each and carts are included"})
    club.settle(where, w[0], "Scottsdale was ranked first by most golfers, fits the $1,000 budget and includes carts for every round.", apply=True)
    stay, s = club.lodging_vote(trip, KEYS)
    club.settle(stay, s[0], "Nine of twelve chose the resort casitas; breakfast and the range are included.")
    packs, p = club.package_vote(trip, KEYS)
    club.settle(packs, p[0], "Eleven of twelve accepted the three-round package.")
    courses, c = club.course_vote(trip, KEYS)
    club.settle(courses, c[0], "Saguaro Ridge scored highest and is closest to the resort.")

    club.move(trip, "confirmed", "Destination, dates and all twelve golfers are confirmed")
    club.itinerary(trip, seats)
    club.rooms_and_rides(trip, seats, KEYS)
    club.travel(trip, KEYS)
    club.documents(trip, (("Resort arrival instructions", "arrival", "Sample link: parking and check-in"),
                          ("Golf booking confirmation", "tee-times", "Sample link: tee times for three rounds"),
                          ("Packing list", "packing", "Sample link: sun protection, two pairs of shoes")))

    commitments = [club.cost(trip, row, "2027-01-15") for row in COSTS]
    for commitment, row in zip(commitments, COSTS):
        club.split(commitment, row[5], seats, KEYS)
    for i, who in enumerate(KEYS):
        if who not in ("michael", "david"):
            club.pay(trip, who, 24 - i, "deposit")
    # One payment is rejected and sent again; one is disputed and settled by the organizer.
    due = [o for o in club.mine(trip, "michael") if o["component"] == "deposit"]
    first = club.record("michael", due[0], 16)
    club.decide_payment(first, "michael", "reject", "The amount has not reached the account yet")
    club.pay(trip, "michael", 12, "deposit")
    deposits = [o for o in club.mine(trip, "david") if o["component"] == "deposit"]
    disputed = club.record("david", deposits[0], 14)
    club.decide_payment(disputed, "david", "reject", "Not visible on the statement")
    club.decide_payment(disputed, "david", "dispute", "My bank shows it left on Monday", by="david")
    for task in club.get("emma", f"/trips/{trip}/finance")["disputes"]:
        club.post("olivia", f"/resolution-tasks/{task['id']}:resolve", {"outcome": "confirm", "reason": "The bank reference was found and matches"})
    club.pay(trip, "david", 11, "deposit")
    reminder = club.get("emma", f"/trips/{trip}/payment-reminders")
    people = [r["participant_id"] for r in reminder if r.get("participant_id")]
    if people:
        club.post("emma", f"/trips/{trip}/payment-reminders", {"participant_ids": people})
    for i, who in enumerate(KEYS):
        club.pay(trip, who, 9 - i % 8)

    course = club.course(trip)
    club.handicaps(trip, KEYS)
    club.post("alex", f"/trips/{trip}/handicaps", {"participant_id": seats["robert"], "index": "19.4", "source": "Organizers' review (sample)",
                                                    "method": "adjusted", "effective_date": ago(0), "adjustment_reason": "Recent rounds were better than the card shows"})
    rounds = [club.round(trip, course, seats, KEYS, name, day, games) for name, day, games in (
        ("Round one", 2, GAMES_ONE), ("Round two", 3, GAMES_TWO), ("Championship round", 4, GAMES_THREE))]
    club.move(trip, "in_progress", "The group has arrived in Scottsdale")
    for number, round_id in enumerate(rounds, 1):
        club.post("olivia", f"/rounds/{round_id}:start")
        club.play(round_id, number, seats, KEYS)

    for commitment in club.get("emma", f"/trips/{trip}/finance")["commitments"]:
        if float(commitment["vendor_owed"]) > 0:
            club.post("emma", f"/commitments/{commitment['id']}/vendor-payments",
                      {"amount": commitment["vendor_owed"], "paid_on": ago(2), "reference": "SAMPLE-VENDOR"})
    photos(club, trip, PHOTOS)
    club.move(trip, "completed", "Last putt holed and everyone is home")
    for attempt in range(3):
        recap = club.post("olivia", f"/trips/{trip}/recaps")
        if recap["generator"] != "template" and "template" not in str(recap["generator"]).lower():
            break
    club.post("olivia", f"/recaps/{recap['id']}:review", {"approve": True, "organizer_note": "A great week. Same group, new desert, next spring?"})
    club.post("olivia", f"/trips/{trip}:reconcile-financials", {"close": True})
    print(f"Added '{DONE}' (closed). Recap written by: {recap['generator']}")


# ------------------------------------------------------------------ the planning copy

def planning(club: Club, group: str):
    trip = club.new_trip(group, LIVE, "PLANNING COPY FOR LIVE DEMONSTRATION. Votes, RSVP, rooms and payments are still open. "
                                      "Synthetic demonstration data: the people, courses and prices are fictional.")
    going = [w for w in KEYS if w not in ("daniel", "laura")]
    for who in going:
        club.rsvp(trip, who, "confirmed")
    club.rsvp(trip, "daniel", "interested", "Waiting to hear about leave")
    club.invite(trip, "sophie", "spectator")
    club.invite(trip, "gary", "guest", redeem=False)
    seats = club.seats(trip)

    dates, d = club.dates_vote(trip, going)
    club.settle(dates, d[1], "March 15 to 18 works for everyone who has answered.")
    club.destination_vote(trip, [w for w in going if w not in ("olivia", "alex", "nina")])
    stay, _ = club.lodging_vote(trip, going)
    club.post("olivia", f"/decisions/{stay}:close")
    club.package_vote(trip, going[:6])
    club.course_vote(trip, going[:7], reveal="live")

    club.itinerary(trip, seats, full=False)
    club.rooms_and_rides(trip, seats, going[:9], rides_to_fill=2)
    club.travel(trip, going[:7])
    club.documents(trip, (("Draft resort quote", "draft-quote", "Sample link: not yet signed"),))

    lodging = club.cost(trip, COSTS[0], ago(5))  # the deposit date has passed, so unpaid shares show as overdue
    golf = club.cost(trip, COSTS[1], "2027-01-15")
    for row in COSTS[2:]:
        club.cost(trip, row, "2027-01-15", status="estimated")
    club.split(lodging, "equal", seats, going)
    club.split(golf, "equal", seats, going)
    for i, who in enumerate(("olivia", "alex", "james", "priya")):
        club.pay(trip, who, 6 - i, "deposit")
    club.pay(trip, "emma", 3, "deposit")
    waiting = next(o for o in club.mine(trip, "sarah") if o["component"] == "deposit")
    club.record("sarah", waiting, 1)  # left for the presenter to confirm

    course = club.course(trip)
    club.handicaps(trip, going)
    club.round(trip, course, seats, going[:8], "Round one", 2, GAMES_ONE)
    photos(club, trip, PHOTOS[:2])
    club.post("olivia", f"/trips/{trip}/actions:remind", {"kind": "travel", "participant_ids": [seats[w] for w in going[7:]]})
    club.documents(trip, ((MARKER, "presenter-notes", "Sample link. Open items: two votes, one payment to confirm, one empty room."),))
    print(f"Added '{LIVE}' (planning).")


def main() -> int:
    logging.disable(logging.INFO)
    if settings.APP_ENV.lower().startswith("prod"):
        print("Demonstration data is never added in production.")
        return 1
    if len(os.environ.get("DEMO_PASSWORD", "")) < 15:
        raise SystemExit("Run through scripts/dev.py, which supplies DEMO_PASSWORD (at least 15 characters).")
    client = TestClient(app)
    club = Club(client, accounts(client))
    group = club.group()
    trips = {t["name"]: t for t in club.get("olivia", "/trips?limit=100")["items"]}
    for name, build, finished in ((DONE, completed, lambda t: t["status"] == "closed"),
                                  (LIVE, planning, lambda t: any(x["title"] == MARKER for x in club.get("olivia", f"/trips/{t['id']}/documents")))):
        if name not in trips:
            build(club, group)
        elif finished(trips[name]):
            print(f"'{name}' is already there; nothing added.")
        else:
            raise SystemExit(f"'{name}' exists but is unfinished or has been edited. Nothing was changed. Use a new database for a fresh copy.")
    print(f"Sign in as {email('olivia')} with DEMO_PASSWORD.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
