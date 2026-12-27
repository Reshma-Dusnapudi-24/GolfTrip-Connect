"""Archive, photos, grounded recap, next trip, mock inventory and operations."""

import json
from io import BytesIO

import httpx
import pytest
from PIL import Image
from sqlalchemy import func, select

from app.modules.ai import drafts
from app.modules.commerce.models import IntentEvent
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401
from test_finance import allocate, commitment, messages
from test_golf import fill, golf  # noqa: F401


def photo(fmt="JPEG", size=(2400, 1200)):
    image, out = Image.new("RGB", size, (20, 40, 60)), BytesIO()
    exif = image.getexif()
    exif[0x010E] = "secret location"
    image.save(out, fmt, exif=exif)
    return out.getvalue()


def upload(world, who, raw=None, expect=201):
    return world.call("POST", who, "/media", expect, files={"file": ("a.jpg", photo() if raw is None else raw, "image/jpeg")},
                      data={"caption": "Sunset on 18"}).json()


def finished(world, golf):
    rid = golf([{"key": "net", "type": "stroke", "title": "Net stroke play"}, {"key": "m", "type": "match", "title": "Match"}])
    fill(world, rid)
    world.post("org", f"/api/rounds/{rid}:finalize")
    world.trip_row.status = "completed"
    world.db.commit()


@pytest.fixture
def model(monkeypatch):
    """Stands in for the local model with scripted replies."""
    calls = []

    def script(*replies):
        queue = list(replies)

        def post(url, **kw):
            calls.append(kw["json"])
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return httpx.Response(200, json={"response": json.dumps(reply)}, request=httpx.Request("POST", url))
        monkeypatch.setattr(drafts.httpx, "post", post)
        return calls
    return script


def sections(*rows):
    return {"sections": [{"heading": h, "intro": i, "fact_ids": f} for h, i, f in rows]}


# ---------------------------------------------------------------- photos

def test_photos_are_cleaned_and_permissioned(world):
    mid = upload(world, "p1")["id"]
    raw = world.call("GET", "p2", f"/api/media/{mid}", 200)
    assert raw.headers["content-type"] == "image/jpeg" and b"secret location" not in raw.content
    with Image.open(BytesIO(raw.content)) as image:
        assert image.size == (1600, 800) and not image.getexif()
    for who in ("guest", "spec", "outsider"):
        world.call("GET", who, f"/api/media/{mid}", 403)
        world.call("GET", who, "/media", 403)
        upload(world, who, expect=403)
    world.call("PUT", "p1", f"/api/media/{mid}/selected", 403, json={"selected": True})
    world.call("PUT", "org", f"/api/media/{mid}/selected", 204, json={"selected": True})
    assert [p["id"] for p in world.get("p3", "/archive")["photos"]] == [mid]
    world.call("DELETE", "p2", f"/api/media/{mid}", 403)
    world.call("DELETE", "p1", f"/api/media/{mid}", 204)


@pytest.mark.parametrize("raw, code", [(b"<svg onload=alert(1)>", 422), (b"", 422), (photo()[:200], 422),
                                       (photo("GIF"), 422), (b"\xff\xd8" + b"0" * (5 * 1024 * 1024), 413)])
def test_files_that_are_not_photos_are_refused(world, raw, code):
    upload(world, "p1", raw, code)


# ---------------------------------------------------------------- recap

def test_recap_is_grounded_reviewed_and_never_published_by_itself(world, golf, model):
    finished(world, golf)
    world.trip_row.status = "in_progress"
    world.db.commit()
    world.post("org", "/recaps", None, 409)
    world.trip_row.status = "completed"
    world.db.commit()
    calls = model(sections(("Tee time", "Old friends and good weather.", ["F1"]), ("The golf", "Here is how it went.", ["F2", "F3"])))
    draft = world.post("org", "/recaps", None, 201)
    assert draft["status"] == "draft" and draft["generator"].startswith("local model")
    said = [f["text"] for s in draft["sections"] for f in s["facts"]]
    assert said[1] == "Day one, Net stroke play: P2 Golfer won with 70." and said == [f["text"] for f in draft["facts"]]
    assert "P2 Golfer and P4 Golfer won, 2 & 1" in said[2]
    assert all(f["source"] for f in draft["facts"])
    prompt = calls[0]["prompt"]
    assert "$" not in prompt and "handicap" not in prompt.lower() and "format" in calls[0]
    assert world.get("p1", "/archive")["recap"] is None and "The Pinehurst 2027 recap is ready" not in messages(world, "p1")
    world.get("p1", "/recaps", 403)
    world.post("p1", f"/api/recaps/{draft['id']}:review", {"approve": True}, 403)
    world.post("org", f"/api/recaps/{draft['id']}:review", {"approve": True, "organizer_note": "Thanks all"})
    assert world.get("p1", "/archive")["recap"]["organizer_note"] == "Thanks all"
    assert "The Pinehurst 2027 recap is ready" in messages(world, "p1")
    world.post("org", f"/api/recaps/{draft['id']}:review", {"approve": False}, 409)


BAD = [
    sections(("The golf", "P1 played beautifully.", ["F1", "F2", "F3"])),
    sections(("The golf", "A round of 68 to remember.", ["F1", "F2", "F3"])),
    sections(("A deserved win", "What a day.", ["F1", "F2", "F3"])),
    sections(("The golf", "What a day.", ["F1", "F2"])),
    sections(("The golf", "What a day.", ["F1", "F2", "F3", "F9"])),
    {"nonsense": True},
]


@pytest.mark.parametrize("reply", BAD)
def test_ungrounded_output_is_replaced_by_the_template(world, golf, model, reply):
    finished(world, golf)
    calls = model(reply, reply)
    draft = world.post("org", "/recaps", None, 201)
    assert draft["generator"] == "template" and len(calls) == 2
    assert sum(len(s["facts"]) for s in draft["sections"]) == 3


def test_recap_works_without_the_model(world, golf, model):
    finished(world, golf)
    model(httpx.ConnectError("down"))
    assert world.post("org", "/recaps", None, 201)["generator"] == "template"


def test_a_stale_recap_cannot_be_approved(world, golf, model):
    finished(world, golf)
    model(httpx.ConnectError("down"))
    draft = world.post("org", "/recaps", None, 201)
    world.trip_row.destination = "Somewhere else"
    world.db.commit()
    world.post("org", f"/api/recaps/{draft['id']}:review", {"approve": True}, 409)


# ---------------------------------------------------------------- archive and next trip

def test_archive_is_permission_filtered(world, golf):
    finished(world, golf)
    allocate(world, commitment(world))
    seen = world.get("p1", "/archive")
    assert seen["champions"]["games"][0]["winners"] == ["P2 Golfer"]
    assert seen["champions"]["most_wins"] == {"count": 2, "names": ["P2 Golfer"]}
    assert seen["finance"] is None and "2400" not in json.dumps(seen)
    for who in ("guest", "spec", "outsider"):
        world.get(who, "/archive", 403)


def test_next_trip_starts_clean_with_the_same_golfers(world, golf):
    world.post("org", ":start-next", {"name": "Bandon 2028"}, 409)
    finished(world, golf)
    world.post("p1", ":start-next", {"name": "Bandon 2028"}, 403)
    tid = world.post("org", ":start-next", {"name": "Bandon 2028"}, 201)["id"]
    people = world.get("org", f"/api/trips/{tid}/roster")
    assert len(people) == 12 and {p["role"] for p in people if not p["is_me"]} == {"player"}
    assert {p["rsvp_status"] for p in people if not p["is_me"]} == {"invited"}
    assert world.get("p1", f"/api/trips/{tid}/finance/me")["obligations"] == [] and world.get("p1", f"/api/trips/{tid}/handicaps") == []
    assert world.get("p1", f"/api/trips/{tid}/actions")[0]["kind"] == "rsvp"


# ---------------------------------------------------------------- mock inventory and consent

def test_mock_offers_are_labelled_and_join_the_vote_like_any_option(world):
    shown = world.get("p1", "/golftrip-offers")
    assert shown["is_mock"] and "Mock" in shown["source"]
    from test_decisions import soon
    did = world.post("org", "/decisions", {"title": "Where to?", "method": "ranked", "deadline": soon(), "time_zone": "UTC"}, 201)["id"]
    world.post("org", "/golftrip-offers/mock-coastal:add", {"decision_id": did}, 201)
    option = world.get("p1", f"/api/decisions/{did}")["options"][0]
    assert "Mock" in json.dumps(option) and "not bookable" in json.dumps(option)
    for who in ("guest", "spec", "outsider"):
        world.get(who, "/golftrip-offers", 403)


def test_interest_needs_consent_and_is_forgotten_when_withdrawn(world):
    url = "/golftrip-offers/mock-desert:interested"
    world.post("p1", url, None, 409)
    profile = {"consent": True, "share_with_golftrip": True, "items": []}
    world.call("PUT", "p1", "/api/preferences/me", 200, json=profile)
    world.post("p1", url, None, 204)

    def stored():
        return world.db.scalar(select(func.count()).select_from(IntentEvent))
    assert stored() == 1
    world.call("PUT", "p1", "/api/preferences/me", 200, json=profile | {"share_with_golftrip": False})
    assert stored() == 0


# ---------------------------------------------------------------- operations

def test_operations_see_health_not_people(world):
    for who in ("org", "p1"):
        world.get(who, "/api/operations/health", 403)
    world.users["outsider"].platform_role = "operations"
    world.db.commit()
    assert "notifications_failed" in world.get("outsider", "/api/operations/health")
    url = f"/api/operations/trips/{world.trip_id}/diagnostics"
    world.get("outsider", url, 422)
    allocate(world, commitment(world))
    body = world.get("outsider", url + "?reason=Ticket+123+payment+stuck")
    assert body["audit"]["valid"] and "Golfer" not in json.dumps(body)
    world.get("outsider", "/finance", 403)  # support gets no trip access
    log = world.get("org", "/audit")
    assert log["verified"] and log["events"][0] | {"id": 0, "at": 0} == {
        "id": 0, "at": 0, "action": "support.viewed", "reason": "Ticket 123 payment stuck", "by": "GolfTrip Connect support"}
    world.get("p1", "/audit", 403)


def test_only_the_offending_line_is_dropped():
    facts = [{"id": "F1", "topic": "The trip", "text": "a"}, {"id": "F2", "topic": "Golf", "text": "b"}]
    draft = drafts.Draft(**sections(("Beginnings", "This is where it began.", ["F1"]),
                                    ("Results", "Confirmed by nine golfers.", ["F2"])))
    clean, issues = drafts.check(draft, facts, {"Pat Lee"})
    assert not issues and [(s.heading, s.intro) for s in clean.sections] == [
        ("Beginnings", "This is where it began."), ("Results", "")]
