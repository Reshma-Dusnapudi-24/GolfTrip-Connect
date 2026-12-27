"""Application-wide input validation: one table of good, bad, boundary and permission cases per module.

A validation matrix is written from this table and from what the server actually answered
(scripts/make_validation_matrix.py), so the matrix cannot claim a result that was not observed.

Rule source: a requirement ID where one applies, otherwise "REC" (recommended improvement).
"""

import csv
import json
import os
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from test_finance import allocate, commitment, mine
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401

TODAY = date.today()


def day(n=0):
    return (TODAY + timedelta(days=n)).isoformat()


def at(days=0, hours=0):
    return (datetime.now(timezone.utc) + timedelta(days=days, hours=hours)).replace(microsecond=0).isoformat()


PARS = [4, 4, 3, 5, 4, 4, 3, 4, 5]
HOLES = [{"number": i + 1, "par": p, "stroke_index": i + 1} for i, p in enumerate(PARS)]
TEE = {"name": "White", "rating": "36.0", "slope": 113}
NUL, INVISIBLE = "Lodge\x00", "\u200b\u200b\u200b"


class Ctx:
    """Builds what a case needs, only when it asks."""

    def __init__(self, world):  # noqa: F811
        self.w = world
        self.trip = world.trip
        self.group = f"/api/groups/{world.group.id}"

    def decision(self, opened=True):
        did = self.w.post("org", "/decisions", {"title": "Where to?", "deadline": at(3), "time_zone": "UTC"}, 201)["id"]
        ids = [self.w.post("org", "/decision-options", {"decision_id": did, "title": t, "kind": "destination",
                                                         "source_name": "Quote"}, 201)["id"] for t in ("North", "South")]
        if opened:
            self.w.post("org", f"/api/decisions/{did}:open")
        return did, ids

    def resource(self, kind="room", name="101", **kw):
        body = {"kind": kind, "place": "Lodge", "name": name, "capacity": 2} | ({"room_type": "shared"} if kind == "room" else {}) | kw
        return self.w.post("co", "/resources", body, 201)["id"]

    def course(self):
        return self.w.post("org", "/courses", {"name": "Test Nine", "source": "Card", "holes": HOLES, "tees": [TEE]}, 201)["id"]

    def obligation(self):
        allocate(self.w, commitment(self.w))
        return mine(self.w, "p1")["obligations"][0]

    def handicaps(self, *names):
        for n in names:
            self.w.post(n, "/handicaps", {"index": "0", "source": "Card", "method": "self_reported",
                                          "effective_date": "2026-01-01"}, 201)

    def round_body(self, **kw):
        self.handicaps("p1", "p2")
        return {"name": "Day one", "course_id": self.course(), "play_date": day(61),
                "players": [{"participant_id": self.w.pid(n), "tee": "White"} for n in ("p1", "p2")],
                "games": [{"key": "net", "type": "stroke", "title": "Net"}]} | kw


CASES = []


def case(cid, module, req, field, rule, kind, valid, invalid, expect, send):
    CASES.append(dict(id=cid, module=module, req=req, field=field, rule=rule, kind=kind, valid=valid,
                      invalid=invalid, expect=expect, send=send))


def field_cases(prefix, module, req, field, send, good, bad):
    """One positive case and the bad values, all sent through the same request."""
    case(f"{prefix}-ok", module, req, field, "A sensible value is accepted", "positive", repr(good), "", 2, lambda c, g=good: send(c, g))
    for n, (value, rule, kind, code) in enumerate(bad, 1):
        case(f"{prefix}-{n}", module, req, field, rule, kind, repr(good), repr(value)[:60], code, lambda c, v=value: send(c, v))


def blank(rule_req="REC"):
    return [("   ", "Blank text is refused", "negative", 422), ("", "Empty text is refused", "negative", 422)]


def junk():
    return [("...---...", "Punctuation alone is not a name", "negative", 422),
            (INVISIBLE, "Invisible characters are not a name", "negative", 422),
            (NUL, "Control characters are refused, never a server error", "security", 422)]


def post(who, url, body):
    return ("POST", who, url, body)


def put(who, url, body):
    return ("PUT", who, url, body)


def patch(who, url, body):
    return ("PATCH", who, url, body)


# ---------------------------------------------------------------- accounts
def register(c, **kw):
    return ("POST", None, "/api/auth/register", {"email": f"v-{uuid4().hex}@example.com", "password": "Fairway-and-Green-2027",
                                                 "first_name": "Ann", "last_name": "Lee", "time_zone": "UTC"} | kw)


field_cases("AUTH-FN", "Registration", "REC", "First name", lambda c, v: register(c, first_name=v), "Ann-Marie",
            [*blank(), *junk(), ("12345", "A person's name needs a letter", "negative", 422),
             ("a" * 101, "At most 100 characters", "boundary", 422)])
case("AUTH-FN-max", "Registration", "REC", "First name", "Exactly 100 characters is accepted", "boundary", "100 letters", "", 2,
     lambda c: register(c, first_name="a" * 100))
case("AUTH-FN-intl", "Registration", "REC", "First name", "Names in any script are accepted", "equivalence", "Zoë, 李", "", 2,
     lambda c: register(c, first_name="李", last_name="O'Brien"))
field_cases("AUTH-EM", "Registration", "REC", "Email", lambda c, v: register(c, email=v), "new.golfer@example.com",
            [("not-an-email", "Must be an email address", "negative", 422), *blank()])
field_cases("AUTH-PW", "Registration", "REC", "Password", lambda c, v: register(c, password=v), "Fairway-and-Green-2027",
            [("short-pass-14c", "At least 15 characters", "boundary", 422), ("x" * 129, "At most 128 characters", "boundary", 422),
             (" " * 20, "Cannot be only spaces", "negative", 422)])
field_cases("AUTH-PH", "Registration", "REC", "Phone", lambda c, v: register(c, phone=v), "+91 98765-43210",
            [("call me", "A phone number holds digits", "negative", 422), ("12", "At least 7 digits", "boundary", 422),
             ("9" * 31, "At most 30 characters", "boundary", 422)])
field_cases("AUTH-TZ", "Registration", "DEC-014", "Time zone", lambda c, v: register(c, time_zone=v), "America/New_York",
            [("Mars/Base", "Must be a real time zone", "negative", 422)])
case("AUTH-LOGIN-1", "Authentication", "SEC", "Login", "Wrong details get one generic refusal", "security", "", "unknown account", 401,
     lambda c: ("POST", None, "/api/auth/login", {"email": "nobody@example.com", "password": "whatever-it-is"}))
case("AUTH-LOGIN-2", "Authentication", "SEC", "Any trip API", "Signed-out callers are refused", "authorization", "", "no token", 401,
     lambda c: ("GET", None, c.trip, None))

# ---------------------------------------------------------------- groups
field_cases("GRP-NM", "Groups", "BR-01", "Group name", lambda c, v: post("org", "/api/groups", {"name": v}), "Saturday Club",
            [*blank(), *junk(), ("g" * 151, "At most 150 characters", "boundary", 422)])
case("GRP-ROLE", "Group members", "REC", "Role", "Only listed roles", "negative", "player", "owner", 422,
     lambda c: post("org", f"{c.group}/members", {"user_id": str(c.w.users["outsider"].id), "role": "owner"}))
case("GRP-DUP", "Group members", "REC", "Member", "Nobody joins twice", "negative", "", "existing member", 409,
     lambda c: post("org", f"{c.group}/members", {"user_id": str(c.w.users["p1"].id), "role": "player"}))
case("GRP-AUTH", "Group members", "SEC", "Add member", "Players cannot add members", "authorization", "organizer", "player", 403,
     lambda c: post("p1", f"{c.group}/members", {"user_id": str(c.w.users["outsider"].id), "role": "player"}))
field_cases("GRP-HR", "Groups", "REC", "House rules", lambda c, v: put("org", f"{c.group}/house-rules", {"house_rules": v}), "1. Winner buys.",
            [(NUL, "Control characters are refused, never a server error", "security", 422),
             ("r" * 4001, "At most 4000 characters", "boundary", 422)])


# ---------------------------------------------------------------- trips
def new_trip(c, **kw):
    return post("org", "/api/trips", {"group_id": str(c.w.group.id), "name": "Spring trip", "start_date": day(100), "end_date": day(103)} | kw)


field_cases("TRIP-NM", "Trip create", "BR-01", "Trip name", lambda c, v: new_trip(c, name=v), "Scottsdale 2027", [*blank(), *junk()])
field_cases("TRIP-CAP", "Trip create", "PLN-001", "Capacity", lambda c, v: new_trip(c, capacity=v), 12,
            [(0, "At least 1", "boundary", 422), (-4, "Cannot be negative", "negative", 422),
             (2.5, "A whole number", "negative", 422), ("twelve", "A number", "negative", 422)])
field_cases("TRIP-BUD", "Trip create", "REC", "Budget per golfer", lambda c, v: new_trip(c, budget_per_person=v), "1800.00",
            [("-1", "Cannot be negative", "negative", 422), ("10.999", "At most 2 decimals", "boundary", 422),
             ("1000001", "At most 1,000,000", "boundary", 422)])
field_cases("TRIP-CUR", "Trip create", "REC", "Currency", lambda c, v: new_trip(c, currency=v), "eur",
            [("ZZZ", "Must be a real ISO 4217 code", "negative", 422), ("US", "Three letters", "negative", 422)])
case("TRIP-DATE-1", "Trip create", "REC", "Dates", "End is not before start", "negative", "", "end < start", 422,
     lambda c: new_trip(c, end_date=day(99)))
case("TRIP-DATE-2", "Trip create", "REC", "Dates", "A one-day trip is accepted", "boundary", "end = start", "", 2,
     lambda c: new_trip(c, end_date=day(100)))
case("TRIP-DATE-3", "Trip create", "REC", "Dates", "Implausible years are refused", "negative", "", "year 0001", 422,
     lambda c: new_trip(c, start_date="0001-01-01", end_date="0001-01-03"))
case("TRIP-SAME", "Trip create", "REC", "Trip", "A group may keep two trips with the same name and dates", "equivalence", "resubmitted", "", 2,
     lambda c: twice(new_trip)(c))
case("TRIP-ED-1", "Trip edit", "REC", "Dates", "A new start cannot pass the saved end", "negative", "", "start after end", 422,
     lambda c: patch("org", c.trip, {"start_date": day(400)}))
case("TRIP-ED-2", "Trip edit", "SEC", "Edit", "Players cannot edit the trip", "authorization", "organizer", "player", 403,
     lambda c: patch("p1", c.trip, {"name": "Mine now"}))
field_cases("TRIP-ASM", "Trip assumptions", "REC", "Trip character", lambda c, v: put("org", f"{c.trip}/assumptions", {"trip_character": v}),
            "Relaxed", [("t" * 201, "At most 200 characters", "boundary", 422), (NUL, "Control characters are refused", "security", 422)])

# ---------------------------------------------------------------- people
case("PPL-ROLE", "People", "PLN-001", "Trip role", "Only listed roles", "negative", "captain", "owner", 422,
     lambda c: patch("org", f"{c.trip}/participants/{c.w.pid('p1')}/role", {"role": "owner"}))
case("PPL-LAST", "People", "BR-01", "Last organizer", "A trip keeps an organizer", "business", "", "remove the only organizer", 409,
     lambda c: ("DELETE", "org", f"{c.trip}/participants/{c.w.pid('org')}", None))
case("PPL-AUTH", "People", "SEC", "Remove", "Players cannot remove anyone", "authorization", "organizer", "player", 403,
     lambda c: ("DELETE", "p1", f"{c.trip}/participants/{c.w.pid('p2')}", None))
case("PPL-RSVP", "RSVP", "PLN-001", "Reply", "Golfers cannot set system statuses", "negative", "confirmed", "waitlisted", 422,
     lambda c: patch("p1", f"{c.trip}/rsvp", {"status": "waitlisted"}))
field_cases("INV-EM", "Invitations", "PLN-001", "Invited email", lambda c, v: post("org", f"{c.trip}/invitations", {"invited_email": v}),
            "friend@example.com", [("friend", "Must be an email address", "negative", 422),
                                   ("a@b..com", "Must be an email address", "negative", 422)])
case("INV-EXP", "Invitations", "PLN-001", "Expiry", "At most 7 days", "boundary", "168 hours", "169 hours", 422,
     lambda c: post("org", f"{c.trip}/invitations", {"invited_email": "x@example.com", "expires_in_hours": 169}))


# ---------------------------------------------------------------- decisions and votes
def new_decision(c, **kw):
    return post("org", f"{c.trip}/decisions", {"title": "Which course?", "deadline": at(3), "time_zone": "UTC"} | kw)


field_cases("DEC-TTL", "Decisions", "DEC-014", "Question", lambda c, v: new_decision(c, title=v), "Which course?", [*blank(), *junk()])
case("DEC-DL", "Decisions", "DEC-014", "Deadline", "Must be in the future", "negative", "in 3 days", "yesterday", 422,
     lambda c: new_decision(c, deadline=at(-1)))
case("DEC-METH", "Decisions", "DEC-003", "Method", "One of the five methods", "negative", "ranked", "random", 422,
     lambda c: new_decision(c, method="random"))


def new_option(c, did=None, **kw):
    did = did or c.decision(opened=False)[0]
    return post("org", f"{c.trip}/decision-options", {"decision_id": did, "title": "East", "kind": "destination", "source_name": "Resort"} | kw)


field_cases("OPT-TTL", "Decision options", "DEC-001", "Option title", lambda c, v: new_option(c, title=v), "East", [*blank(), *junk()])
field_cases("OPT-SRC", "Decision options", "BR-02", "Source", lambda c, v: new_option(c, source_name=v), "Resort quote", [*blank(), *junk()])
case("OPT-PRICE-1", "Decision options", "DEC-002", "Price", "A price needs a basis", "negative", "per_person", "no basis", 422,
     lambda c: new_option(c, price_amount="900"))
case("OPT-PRICE-2", "Decision options", "DEC-002", "Price", "Cannot be negative", "negative", "900", "-1", 422,
     lambda c: new_option(c, price_amount="-1", price_basis="group"))
case("OPT-DATES", "Decision options", "DEC-002", "Dates", "End is not before start", "negative", "", "end < start", 422,
     lambda c: new_option(c, start_date=day(10), end_date=day(9)))
case("OPT-URL", "Decision options", "DEC-001", "Link", "Only web links", "security", "https://…", "javascript:alert(1)", 422,
     lambda c: new_option(c, source_url="javascript:alert(1)"))
case("OPT-DUP", "Decision options", "DEC-013", "Option", "The same option is not listed twice", "negative", "", "North again", 409,
     lambda c: new_option(c, did=c.decision(opened=False)[0], title="north", source_name="Quote"))
case("OPT-CHK", "Decision options", "BR-02", "Price checked at", "A check cannot be in the future", "negative", "today", "next week", 422,
     lambda c: new_option(c, source_checked_at=at(7)))


def ballot(c, answers=None, who="p1", did=None, ids=None, **kw):
    if did is None:
        did, ids = c.decision()
    version = c.w.get("org", f"/api/decisions/{did}")["options_version"]
    body = {"options_version": version, "ballot": answers(ids) if answers else {ids[0]: 1, ids[1]: 2}} | kw
    return post(who, f"/api/decisions/{did}/votes", body)


case("VOTE-OK", "Voting", "DEC-003", "Ballot", "A full ranking is accepted", "positive", "1, 2", "", 2, lambda c: ballot(c))
case("VOTE-EMPTY", "Voting", "DEC-013", "Ballot", "An empty ballot is refused", "negative", "", "{}", 422, lambda c: ballot(c, lambda i: {}))
case("VOTE-RANK", "Voting", "DEC-003", "Ballot", "Two options cannot share a rank", "negative", "1, 2", "1, 1", 422,
     lambda c: ballot(c, lambda i: {i[0]: 1, i[1]: 1}))
case("VOTE-UNK", "Voting", "DEC-013", "Ballot", "Only this decision's options", "negative", "", "unknown option", 422,
     lambda c: ballot(c, lambda i: {str(uuid4()): 1}))
case("VOTE-AUTH", "Voting", "DEC-013", "Voter", "Guests cannot vote", "authorization", "player", "guest", 403, lambda c: ballot(c, who="guest"))
case("VOTE-STALE", "Voting", "DEC-013", "Version", "An old option list is refused", "business", "current", "0", 409,
     lambda c: ballot(c, options_version=0))
case("VOTE-NOTE", "Voting", "DEC-005", "Note", "Control characters are refused", "security", "", "NUL", 422, lambda c: ballot(c, note=NUL))
case("VOTE-CON", "Voting", "DEC-006", "Constraint detail", "A constraint needs words", "negative", "", "......", 422,
     lambda c: ballot(c, constraints=[{"kind": "date", "detail": "......"}]))
case("VOTE-MAX", "Voting", "DEC-007", "Maximum price", "Cannot be negative", "negative", "", "-1", 422,
     lambda c: ballot(c, conditions=[{"option_id": str(uuid4()), "max_price": "-1"}]))


def finalize(c, rationale="Clear favourite of the group", **kw):
    did, ids = c.decision()
    c.w.post("org", f"/api/decisions/{did}:close")
    return post("org", f"/api/decisions/{did}:finalize", {"outcome_option_id": ids[0], "rationale": rationale,
                                                          "low_participation_reason": "Deadline reached"} | kw)


field_cases("FIN-RAT", "Decision finalization", "BR-06", "Rationale", lambda c, v: finalize(c, v), "Clear favourite of the group",
            [("          ", "Blank text is refused", "negative", 422), ("..........", "A reason needs words", "negative", 422),
             ("because", "At least 10 characters", "boundary", 422)])
case("FIN-OTHER", "Decision finalization", "BR-06", "Outcome", "Only an option of this decision", "negative", "", "random id", 422,
     lambda c: finalize(c, outcome_option_id=str(uuid4())))


# ---------------------------------------------------------------- itinerary, documents, travel
def new_item(c, **kw):
    return post("co", f"{c.trip}/itinerary", {"kind": "round", "title": "No. 2 course", "starts_at": at(61), "time_zone": "UTC"} | kw)


field_cases("ITN-TTL", "Itinerary", "PLN-003", "Title", lambda c, v: new_item(c, title=v), "No. 2 course", [*blank(), *junk()])
case("ITN-END", "Itinerary", "PLN-003", "Times", "The end is after the start", "negative", "", "end before start", 422,
     lambda c: new_item(c, ends_at=at(60)))
case("ITN-YEAR", "Itinerary", "PLN-003", "Start", "Implausible years are refused", "negative", "", "year 9999", 422,
     lambda c: new_item(c, starts_at="9999-01-01T08:00:00+00:00"))


def twice(first):
    """Sends the same creation a second time."""
    def send(c):
        request = first(c)
        c.w.call(request[0], request[1], request[2], 201, json=request[3])
        return request
    return send


case("ITN-DUP", "Itinerary", "PLN-003", "Event", "The same event is not added twice", "negative", "", "resubmitted", 409,
     twice(lambda c: new_item(c)))
case("ITN-AUTH", "Itinerary", "SEC", "Add event", "Players cannot edit the plan", "authorization", "co-organizer", "player", 403,
     lambda c: post("p1", f"{c.trip}/itinerary", {"kind": "meal", "title": "Dinner", "starts_at": at(61), "time_zone": "UTC"}))


def doc(c, **kw):
    return post("co", f"{c.trip}/documents", {"title": "Lodge booking", "url": "https://example.com/a.pdf"} | kw)


field_cases("DOC-TTL", "Documents", "REC", "Title", lambda c, v: doc(c, title=v), "Lodge booking", [*blank(), *junk()])
case("DOC-URL", "Documents", "REC", "Link", "Only web links", "security", "https://…", "file:///etc/passwd", 422,
     lambda c: doc(c, url="file:///etc/passwd"))
case("DOC-DUP", "Documents", "REC", "Link", "The same link is not added twice", "negative", "", "resubmitted", 409, twice(lambda c: doc(c)))


def travel(c, **kw):
    return put("p1", f"{c.trip}/travel/me", {"arrival": {"mode": "flight", "at": at(60), "place": "PHX"},
                                             "departure": {"mode": "flight", "at": at(63), "place": "PHX"}} | kw)


case("TRV-OK", "Travel details", "PLN-002", "Arrival and departure", "A sensible plan is accepted", "positive", "PHX", "", 2,
     lambda c: travel(c))
case("TRV-ORDER", "Travel details", "PLN-002", "Times", "Departure is after arrival", "negative", "", "reversed", 422,
     lambda c: travel(c, departure={"mode": "flight", "at": at(59), "place": "PHX"}))
case("TRV-PLACE", "Travel details", "PLN-002", "Airport or place", "A place needs letters or digits", "negative", "PHX", "--", 422,
     lambda c: travel(c, arrival={"mode": "flight", "at": at(60), "place": "--"}))


# ---------------------------------------------------------------- rooms and rides
def new_room(c, **kw):
    return post("co", f"{c.trip}/resources", {"kind": "room", "place": "Desert Lodge", "name": "101", "room_type": "shared", "capacity": 2} | kw)


field_cases("ROOM-PL", "Rooms", "PLN-004", "Property", lambda c, v: new_room(c, place=v), "Desert Lodge",
            [*blank(), *junk(), ("12345", "A property needs a name, not only digits", "negative", 422)])
field_cases("ROOM-NM", "Rooms", "PLN-004", "Room name or number", lambda c, v: new_room(c, name=v), "101", [*blank(), *junk()])
field_cases("ROOM-CAP", "Rooms", "PLN-004", "Capacity", lambda c, v: new_room(c, capacity=v), 2,
            [(0, "At least 1", "boundary", 422), (61, "At most 60", "boundary", 422), (1.5, "A whole number", "negative", 422)])
case("ROOM-TYPE", "Rooms", "PLN-004", "Room type", "A room has a type", "negative", "shared", "none", 422,
     lambda c: new_room(c, room_type=None))
case("ROOM-LEAVE", "Rooms", "PLN-004", "Departure time", "A room has no departure time", "negative", "", "set on a room", 422,
     lambda c: new_room(c, departs_at=at(60)))
case("ROOM-DUP", "Rooms", "PLN-004", "Room", "A room is not listed twice at a property", "negative", "", "same name", 409,
     lambda c: new_room(c, place="lodge", name=" 101a ") if c.resource(name="101A") else None)
case("RIDE-OK", "Rides", "PLN-004", "Ride", "A ride with a time is accepted", "positive", "Airport van", "", 2,
     lambda c: post("co", f"{c.trip}/resources", {"kind": "ride", "place": "PHX airport", "name": "Van", "capacity": 6, "departs_at": at(60)}))
case("RIDE-DUP", "Rides", "PLN-004", "Ride", "The same ride is not listed twice", "negative", "", "same name, place and time", 409,
     twice(lambda c: post("co", f"{c.trip}/resources", {"kind": "ride", "place": "PHX", "name": "Van", "capacity": 6, "departs_at": at(60)})))
case("RIDE-AUTH", "Rides", "SEC", "Add ride", "Players cannot create rides", "authorization", "co-organizer", "player", 403,
     lambda c: post("p1", f"{c.trip}/resources", {"kind": "ride", "place": "PHX", "name": "Van", "capacity": 6}))


def seat(c, names, resource=None, **row):
    return put("co", f"/api/resources/{resource or c.resource()}/assignments",
               {"assignments": [{"participant_id": c.w.pid(n)} | row for n in names]})


case("SEAT-OK", "Room assignments", "PLN-004", "Occupants", "Filling to capacity is accepted", "boundary", "2 of 2", "", 2,
     lambda c: seat(c, ["p1", "p2"]))
case("SEAT-FULL", "Room assignments", "PLN-004", "Occupants", "Capacity is enforced", "boundary", "2", "3 in a room for 2", 409,
     lambda c: seat(c, ["p1", "p2", "p3"]))
case("SEAT-TWICE", "Room assignments", "PLN-004", "Occupants", "A golfer is listed once", "negative", "", "same golfer twice", 422,
     lambda c: seat(c, ["p1", "p1"]))
case("SEAT-GUEST", "Room assignments", "BR-14", "Occupants", "Only travelling golfers", "business", "player", "spectator", 422,
     lambda c: seat(c, ["spec"]))
case("SEAT-NIGHTS", "Room assignments", "PLN-004", "Nights", "No more nights than the trip has", "business", "3 nights", "10 nights", 422,
     lambda c: seat(c, ["p1"], nights=10))
case("SEAT-RIDE-NIGHTS", "Ride assignments", "PLN-004", "Nights", "A ride has no nights", "negative", "", "nights on a ride", 422,
     lambda c: seat(c, ["p1"], resource=c.resource("ride", "Van"), nights=2))


def same_time_rides(c):
    when = at(60)
    first, second = c.resource("ride", "Van A", departs_at=when), c.resource("ride", "Van B", departs_at=when)
    c.w.call("PUT", "co", f"/api/resources/{first}/assignments", 204, json={"assignments": [{"participant_id": c.w.pid("p1")}]})
    return seat(c, ["p1"], resource=second)


case("SEAT-RIDE-CLASH", "Ride assignments", "PLN-004", "Passengers", "Nobody is in two rides leaving together", "business", "",
     "same departure time", 409, same_time_rides)


# ---------------------------------------------------------------- money
def cost(c, **kw):
    return post("org", f"{c.trip}/cost-commitments", {"vendor": "Pine Lodge", "description": "Rooms", "category": "lodging",
                                                      "amount": "2400.00", "balance_due": day(40), "recipient_user_id": str(c.w.users["org"].id)} | kw)


field_cases("COST-VEN", "Cost commitments", "FIN-001", "Vendor", lambda c, v: cost(c, vendor=v), "Pine Lodge",
            [*blank(), *junk(), ("99999", "A vendor needs a name, not only digits", "negative", 422)])
field_cases("COST-AMT", "Cost commitments", "FIN-001", "Amount", lambda c, v: cost(c, amount=v), "0.01",
            [("0", "More than zero", "boundary", 422), ("-5", "Cannot be negative", "negative", 422),
             ("1.001", "At most 2 decimals", "boundary", 422), ("12345678901.00", "At most 10 digits before the point", "boundary", 422)])
case("COST-CUR", "Cost commitments", "REC", "Currency", "Only US dollars for costs", "business", "USD", "EUR", 422,
     lambda c: cost(c, currency="EUR"))
case("COST-DEP", "Cost commitments", "FIN-005", "Deposit", "Not more than the total", "business", "600", "3000", 422,
     lambda c: cost(c, deposit_amount="3000", deposit_due=day(5)))
case("COST-DUE", "Cost commitments", "FIN-005", "Due dates", "Balance is not due before the deposit", "business", "", "reversed", 422,
     lambda c: cost(c, deposit_amount="600", deposit_due=day(10), balance_due=day(5)))
case("COST-DUP", "Cost commitments", "FIN-001", "Cost", "The same cost is not recorded twice", "negative", "", "resubmitted", 409,
     twice(lambda c: cost(c)))
case("COST-AUTH", "Cost commitments", "FIN-012", "Record cost", "Players cannot record costs", "authorization", "organizer", "player", 403,
     lambda c: post("p1", f"{c.trip}/cost-commitments", {"vendor": "Pine", "description": "Rooms", "category": "lodging", "amount": "5", "balance_due": day(40)}))
case("ALLOC-PCT", "Allocations", "FIN-004", "Percentages", "Percentages add to 100", "business", "100", "90", 422,
     lambda c: post("org", f"/api/commitments/{commitment(c.w)}:allocate", {
         "method": "percentage", "participant_ids": [c.w.pid("p1"), c.w.pid("p2")], "values": {c.w.pid("p1"): "50", c.w.pid("p2"): "40"}}))
case("ALLOC-EXACT", "Allocations", "FIN-003", "Exact amounts", "Exact amounts add to the total", "business", "2400", "100", 422,
     lambda c: post("org", f"/api/commitments/{commitment(c.w)}:allocate", {
         "method": "exact", "participant_ids": [c.w.pid("p1")], "values": {c.w.pid("p1"): "100"}}))
case("ALLOC-WHY", "Allocations", "FIN-016", "Change", "Changing what golfers owe needs the preview", "business", "", "no effect_id", 409,
     lambda c: post("org", f"/api/commitments/{c.obligation() and c.w.get('org', '/finance')['commitments'][0]['id']}:allocate",
                    {"method": "equal", "dry_run": False, "participant_ids": [c.w.pid("p1")]}))


def payment(c, who="p1", **kw):
    o = c.obligation()
    return post(who, f"/api/obligations/{o['id']}/payment-records", {"idempotency_key": str(uuid4()), "amount": "10.00",
                                                                     "paid_on": day(), "method_label": "Venmo"} | kw)


case("PAY-OK", "Payment records", "FIN-007", "Payment", "A partial payment is accepted", "positive", "10.00", "", 2, lambda c: payment(c))
for cid, rule, kw, code in [
    ("PAY-ZERO", "Amount is more than zero", {"amount": "0"}, 422), ("PAY-OVER", "No more than is owed", {"amount": "99999"}, 422),
    ("PAY-FUT", "Paid date is not in the future", {"paid_on": day(2)}, 422),
    ("PAY-OLD", "Implausible years are refused", {"paid_on": "0001-01-01"}, 422),
    ("PAY-CARD", "Card numbers are never stored", {"reference": "4111 1111 1111 1111"}, 422),
    ("PAY-METH", "Method needs words", {"method_label": "--"}, 422), ("PAY-NUL", "Control characters are refused", {"evidence": NUL}, 422)]:
    case(cid, "Payment records", "FIN-006", "Payment", rule, "negative", "", str(kw)[:60], code, lambda c, k=kw: payment(c, **k))
case("PAY-AUTH", "Payment records", "FIN-012", "Payer", "Nobody records against another golfer's share", "authorization", "own share",
     "another's", 403, lambda c: payment(c, who="p2"))
case("REFUND-1", "Refunds", "FIN-014", "Refund", "No refund beyond what was collected", "business", "", "refund with nothing paid", 422,
     lambda c: post("org", f"/api/obligations/{c.obligation()['id']}/adjustments", {"kind": "refund", "amount": "5", "reason": "Returned"}))
case("REFUND-2", "Refunds", "FIN-014", "Reason", "A reason needs words", "negative", "", ".....", 422,
     lambda c: post("org", f"/api/obligations/{c.obligation()['id']}/adjustments", {"kind": "waiver", "amount": "5", "reason": "....."}))
case("RECON-TOL", "Reconciliation", "FIN-017", "Tolerance", "Not negative", "boundary", "1.00", "-0.01", 422,
     lambda c: put("org", f"{c.trip}/finance/tolerance", {"tolerance": "-0.01", "reason": "Rounding"}))
case("RECON-CLOSE", "Reconciliation", "FIN-017", "Close", "Only a completed trip closes", "business", "completed", "planning", 409,
     lambda c: post("org", f"{c.trip}:reconcile-financials", {"close": True}))

# ---------------------------------------------------------------- golf
field_cases("CRS-NM", "Golf courses", "GLF-001", "Course name",
            lambda c, v: post("org", f"{c.trip}/courses", {"name": v, "source": "Card", "holes": HOLES, "tees": [TEE]}), "Pinehurst No. 2",
            [*blank(), *junk(), ("123", "A course needs a name, not only digits", "negative", 422)])
case("CRS-DUP", "Golf courses", "GLF-001", "Course", "A course is added once; changes are new versions", "negative", "", "same name", 409,
     twice(lambda c: post("org", f"{c.trip}/courses", {"name": "Test Nine", "source": "Card", "holes": HOLES, "tees": [TEE]})))
case("CRS-PAR", "Golf courses", "GLF-001", "Par", "Par is 3 to 6", "boundary", "4", "7", 422,
     lambda c: post("org", f"{c.trip}/courses", {"name": "Odd", "source": "Card", "tees": [TEE],
                                                 "holes": [HOLES[0] | {"par": 7}, *HOLES[1:]]}))
field_cases("HCP-IDX", "Handicaps", "GLF-002", "Handicap index",
            lambda c, v: post("p1", f"{c.trip}/handicaps", {"index": v, "source": "Card", "method": "self_reported", "effective_date": day()}),
            "54.0", [("54.1", "At most 54.0", "boundary", 422), ("-10.1", "At least -10.0", "boundary", 422),
                     ("12.34", "One decimal place", "boundary", 422)])
case("HCP-FUT", "Handicaps", "GLF-002", "Effective date", "Cannot be in the future", "negative", "today", "next year", 422,
     lambda c: post("p1", f"{c.trip}/handicaps", {"index": "5", "source": "Card", "method": "self_reported", "effective_date": day(365)}))
case("HCP-AUTH", "Handicaps", "SEC", "Golfer", "A golfer cannot set another's handicap", "authorization", "own", "another's", 403,
     lambda c: post("p1", f"{c.trip}/handicaps", {"participant_id": c.w.pid("p2"), "index": "5", "source": "Card",
                                                  "method": "self_reported", "effective_date": day()}))
case("RND-OK", "Rounds", "GLF-003", "Round", "A complete round is accepted", "positive", "2 players", "", 2,
     lambda c: post("org", f"{c.trip}/rounds", c.round_body()))
case("RND-NM", "Rounds", "GLF-003", "Round name", "A name needs letters or digits", "negative", "Day one", "--", 422,
     lambda c: post("org", f"{c.trip}/rounds", c.round_body(name="--")))
case("RND-NOONE", "Rounds", "GLF-003", "Players", "A round has players", "negative", "", "none", 422,
     lambda c: post("org", f"{c.trip}/rounds", c.round_body(players=[])))
case("RND-TEE", "Rounds", "GLF-003", "Tee", "Only a tee of the course", "negative", "White", "Gold", 422,
     lambda c: post("org", f"{c.trip}/rounds", c.round_body(players=[{"participant_id": c.w.pid("p1"), "tee": "Gold"}])))


def same_round(c):
    body = c.round_body()
    c.w.post("org", "/rounds", body, 201)
    return post("org", f"{c.trip}/rounds", body)


case("RND-DUP", "Rounds", "GLF-003", "Round", "The same round is not created twice", "negative", "", "resubmitted", 409, same_round)


def scores(c, **event):
    rid = c.w.post("org", "/rounds", c.round_body(), 201)["id"]
    c.w.post("org", f"/api/rounds/{rid}:start", None, 204)
    body = {"id": str(uuid4()), "player_id": c.w.pid("p1"), "hole": 1, "strokes": 4, "parents": [], "device_seq": 1,
            "recorded_at": at()} | event
    return post("p1", f"/api/rounds/{rid}/score-events:sync", {"device_id": "device-p1-0001", "events": [body]})


case("SCR-OK", "Scoring", "SCR-001", "Score", "A score is accepted", "positive", "4", "", 2, lambda c: scores(c))
for cid, rule, kw in [("SCR-ZERO", "Strokes are 1 to 20", {"strokes": 0}), ("SCR-HOLE", "The hole is on the course", {"hole": 18}),
                      ("SCR-BIG", "Strokes are 1 to 20", {"strokes": 21})]:
    case(cid, "Offline sync", "SCR-001", "Score event", rule + " (entry rejected, batch answered)", "boundary", "", str(kw), "rejected",
         lambda c, k=kw: scores(c, **k))

# ---------------------------------------------------------------- memories, notifications, settings, preferences
case("MEM-TYPE", "Memories", "MEM-001", "Photo", "Only real images", "security", "JPEG", "text file", 422,
     lambda c: ("FILE", "p1", f"{c.trip}/media", (b"not an image", "Sunset")))
case("MEM-CAP", "Memories", "MEM-001", "Caption", "Control characters are refused", "security", "Sunset", "NUL", 422,
     lambda c: ("FILE", "p1", f"{c.trip}/media", (None, NUL)))
def next_trip_named(c, name):
    c.w.trip_row.status = "completed"
    c.w.db.commit()
    return post("org", f"{c.trip}:start-next", {"name": name})


case("MEM-NEXT", "Trip closure", "MEM-001", "Next trip name", "A name needs words", "negative", "Next year", "--", 422,
     lambda c: next_trip_named(c, "--"))
case("MEM-EARLY", "Trip closure", "MEM-001", "Next trip", "Only after this one is finished", "business", "completed", "planning", 409,
     lambda c: post("org", f"{c.trip}:start-next", {"name": "Next year"}))
case("AI-EARLY", "AI recap", "MEM-002", "Draft", "Only from a finished trip", "business", "completed", "planning", 409,
     lambda c: post("org", f"{c.trip}/recaps", None))
case("SET-OK", "Settings", "REC", "Muted categories", "A listed category is accepted", "positive", "payments", "", 2,
     lambda c: put("p1", "/api/settings/notifications", {"email": True, "muted": ["payments"]}))
case("SET-BAD", "Settings", "REC", "Muted categories", "Unknown categories are refused, not dropped", "negative", "payments", "everything", 422,
     lambda c: put("p1", "/api/settings/notifications", {"email": True, "muted": ["everything"]}))
field_cases("PREF-VAL", "Preferences", "DEC-012", "Saved preference",
            lambda c, v: put("p1", "/api/preferences/me", {"consent": True, "items": [{"key": "dining", "value": v}]}), "Vegetarian",
            [*blank(), (NUL, "Control characters are refused", "security", 422)])
case("PREF-CONSENT", "Preferences", "DEC-012", "Consent", "Nothing is kept without consent", "business", "true", "false", 422,
     lambda c: put("p1", "/api/preferences/me", {"consent": False, "items": []}))
case("ACT-KIND", "Notifications", "PLN-002", "Reminder", "Only known task kinds", "negative", "rsvp", "payment", 422,
     lambda c: post("org", f"{c.trip}/actions:remind", {"kind": "payment", "participant_ids": [c.w.pid("p1")]}))
case("OPS-AUTH", "Operations", "SEC", "Support screens", "Trip users are not operators", "authorization", "operator", "organizer", 403,
     lambda c: ("GET", "org", "/api/operations/health", None))


def send(world, who, method, url, body):  # noqa: F811
    if method == "FILE":
        raw, caption = body
        if raw is None:
            from test_memories import photo
            raw = photo()
        return world.call("POST", who, url, files={"file": ("a.jpg", raw, "image/jpeg")}, data={"caption": caption})
    if who is None:
        return world.client.request(method, url, json=body)
    return world.call(method, who, url, json=body)


@pytest.mark.parametrize("spec", CASES, ids=[c["id"] for c in CASES])
def test_validation_rule(world, spec):  # noqa: F811
    context = Ctx(world)
    method, who, url, body = spec["send"](context)
    try:
        response = send(world, who, method, url, body)
        status, detail = response.status_code, response.text[:160]
    except Exception as error:  # an unhandled server error surfaces as an exception in the test client
        status, detail = 500, f"{type(error).__name__}"
    expected = spec["expect"]
    if expected == "rejected":
        passed = status == 200 and response.json()["results"][0]["status"] == "rejected"
    else:
        passed = status // 100 == 2 if expected == 2 else status == expected
    if os.environ.get("VALIDATION_RESULTS"):
        with open(os.environ["VALIDATION_RESULTS"], "a", encoding="utf-8", newline="") as out:
            csv.writer(out).writerow([spec["id"], status, "pass" if passed else "fail",
                                      json.dumps({k: spec[k] for k in ("module", "req", "field", "rule", "kind", "valid", "invalid", "expect")})])
    assert passed, f"{spec['id']}: expected {expected}, got {status} {detail}"
