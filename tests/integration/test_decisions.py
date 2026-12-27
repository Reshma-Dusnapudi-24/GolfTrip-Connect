"""Step 1: DEC-001 to DEC-014 and the step exit criterion."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.modules.audit.models import AuditEvent
from app.modules.decisions.models import Decision, VoteResponse
from app.modules.decisions.service import close_expired
from app.modules.notifications.models import OutboxEvent
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import GOLFERS, world  # noqa: F401

SECRET = "My divorce makes budget tight PRIVATE-MARKER"


def soon(**kw):
    return (datetime.now(timezone.utc) + timedelta(**(kw or {"days": 3}))).isoformat()


def option(world, did, title, who="org", expect=201, **extra):
    body = {"decision_id": did, "title": title, "kind": "destination", "source_name": "Resort quote",
            "price_amount": "1800.00", "price_basis": "per_person", **extra}
    return world.post(who, "/decision-options", body, expect)


@pytest.fixture
def decision(world):  # noqa: F811
    def make(method="ranked", titles=("Pinehurst", "Bandon"), start=True, **extra):
        did = world.post("org", "/decisions", {"title": "Where to?", "method": method, "deadline": soon(),
                                               "time_zone": "America/New_York", **extra}, 201)["id"]
        ids = [option(world, did, t)["id"] for t in titles]
        if start:
            world.post("org", f"/api/decisions/{did}:open")
        return did, ids
    return make


def vote(world, who, did, ballot, expect=201, version=None, **extra):
    version = version if version is not None else world.get(who, f"/api/decisions/{did}")["options_version"]
    return world.post(who, f"/api/decisions/{did}/votes", {"options_version": version, "ballot": ballot, **extra}, expect)


def test_exit_criterion_twelve_golfers_with_a_late_option(world, decision):
    did, (pine, bandon) = decision()
    assert len(GOLFERS) == 12
    for i, who in enumerate(GOLFERS):
        order = {pine: 1, bandon: 2} if i < 7 else {pine: 2, bandon: 1}
        vote(world, who, did, order, reasons=[{"code": "price", "option_id": pine}])
    late = option(world, did, "Streamsong", late_action="extend", new_deadline=soon(days=6))["id"]
    seen = world.get("org", f"/api/decisions/{did}")
    assert {p["status"] for p in seen["participation"]["people"]} == {"needs_review"}
    for who in GOLFERS[:10]:
        vote(world, who, did, {late: 1, pine: 2, bandon: 3})
    world.post("org", f"/api/decisions/{did}:close")
    results = world.get("p1", f"/api/decisions/{did}")["results"]
    assert results["leaders"] == [late]
    assert next(r for r in results["rows"] if r["option_id"] == late)["not_seen_by"] == 2
    record = world.post("org", f"/api/decisions/{did}:finalize", {
        "outcome_option_id": late, "rationale": "Clear favorite once everyone saw it", "apply_to_trip": True})
    assert record["participation"] == {"eligible": 12, "responded": 10, "percent": 83}
    assert record["overrode_result"] is False and len(record["option_snapshot"]) == 3
    assert world.get("p1", "")["destination"] == "Streamsong"


def test_options_show_source_freshness_unknowns_and_normalized_price(world, decision):
    did, _ = decision(start=False)
    world.trip_row.capacity = 12
    option(world, did, "House", price_amount="24000.00", price_basis="group", attachments=[
        {"label": "Quote", "url": "https://example.com/q.pdf"}], expires_at=soon(days=-1))
    house = world.get("p1", f"/api/decisions/{did}")["options"][-1]
    assert house["per_person"] == "2000.00" and house["per_person_is_estimate"] is True
    assert "divided by 12" in house["per_person_note"] and house["price_amount"] == "24000.00"
    assert house["expired"] and house["added_by"] == "Org Golfer" and "lodging" in house["unknowns"]


def test_private_notes_never_reach_the_group(world, decision):
    did, (pine, bandon) = decision(reveal="live")
    vote(world, "p1", did, {pine: 1, bandon: 2}, note=SECRET, note_visibility="organizer",
         constraints=[{"kind": "budget", "detail": "CONSTRAINT-MARKER max 1500"}],
         conditions=[{"option_id": pine, "acceptable_if": "CONDITION-MARKER upgraded room"}])
    vote(world, "p2", did, {pine: 1, bandon: 2}, note="Direct flight for me")
    assert SECRET in json.dumps(world.get("org", f"/api/decisions/{did}"))
    assert SECRET in json.dumps(world.get("p1", f"/api/decisions/{did}"))  # the author sees their own
    world.post("org", f"/api/decisions/{did}:finalize", {
        "outcome_option_id": pine, "rationale": "Best overall fit for us", "low_participation_reason": "Rate expires tonight"})
    for who in ("p2", "co", "fin", "cap"):
        for url in (f"/api/decisions/{did}", f"/api/decisions/{did}/records", f"/api/decisions/{did}/reasons", "/decisions"):
            body = json.dumps(world.get(who, url))
            assert not any(m in body for m in ("PRIVATE-MARKER", "CONSTRAINT-MARKER", "CONDITION-MARKER")), (who, url)
    for table in (AuditEvent.data, OutboxEvent.payload):
        assert "MARKER" not in json.dumps(world.db.scalars(select(table)).all())


def test_choices_hidden_until_reveal(world, decision):
    did, (pine, bandon) = decision()
    vote(world, "p1", did, {pine: 1, bandon: 2}, note="visible later")
    for who in ("org", "p2"):
        body = world.get(who, f"/api/decisions/{did}")
        assert body["results"] is None and body["reasons"] is None and body["group_notes"] == []
        assert next(p for p in body["participation"]["people"] if p["name"] == "P1 Golfer")["status"] == "responded"
    world.post("org", f"/api/decisions/{did}:close")
    assert world.get("p2", f"/api/decisions/{did}")["group_notes"][0]["note"] == "visible later"


def test_revision_keeps_history_and_counts_once(world, decision):
    did, (pine, bandon) = decision(method="single", reveal="live")
    vote(world, "p1", did, {pine: True})
    vote(world, "p1", did, {bandon: True})
    body = world.get("p1", f"/api/decisions/{did}")
    assert {r["option_id"]: r["value"] for r in body["results"]["rows"]} == {pine: 0, bandon: 1}
    history = world.get("p1", f"/api/decisions/{did}/my-history")
    assert [(h["revision"], h["is_current"]) for h in history] == [(1, False), (2, True)]


def test_late_option_needs_an_explicit_choice(world, decision):
    did, _ = decision()
    option(world, did, "Late", expect=409)
    option(world, did, "Late", expect=422, late_action="justify")
    option(world, did, "Late", who="p1", expect=409, late_action="reopen", new_deadline=soon())
    before = world.get("p1", f"/api/decisions/{did}")
    assert len(before["options"]) == 2  # refused attempts changed nothing
    option(world, did, "Late", late_action="justify", justification="Same resort, different rate plan")
    assert world.get("p1", f"/api/decisions/{did}")["options"][-1]["late_justification"]


def test_stale_ballot_is_refused(world, decision):
    did, (pine, bandon) = decision()
    version = world.get("p1", f"/api/decisions/{did}")["options_version"]
    option(world, did, "Late", late_action="extend", new_deadline=soon(days=5))
    vote(world, "p1", did, {pine: 1, bandon: 2}, expect=409, version=version)


@pytest.mark.parametrize("method,ballot", [
    ("ranked", {0: 1, 1: 1}), ("ranked", {0: 2}), ("single", {0: True, 1: True}), ("single", {0: False}),
    ("score", {0: 6, 1: 1}), ("score", {0: 3}), ("score", {0: True, 1: True}), ("availability", {0: "yes"}),
    ("approval", {0: "yes"}),
])
def test_invalid_ballots(world, decision, method, ballot):
    did, ids = decision(method=method)
    vote(world, "p1", did, {ids[i]: v for i, v in ballot.items()}, expect=422)


def test_deadline_is_enforced_and_reopen_restores_voting(world, decision):
    did, (pine, bandon) = decision()
    row = world.db.scalar(select(Decision).where(Decision.trip_id == world.trip_id))
    row.deadline = datetime.now(timezone.utc) - timedelta(minutes=1)
    world.db.commit()
    vote(world, "p1", did, {pine: 1, bandon: 2}, expect=409)
    close_expired(world.db)
    assert world.get("p1", f"/api/decisions/{did}")["status"] == "closed"
    world.post("org", f"/api/decisions/{did}:reopen", {"deadline": soon(), "reason": "New flight prices arrived"})
    vote(world, "p1", did, {pine: 1, bandon: 2})


def test_low_participation_and_override_are_recorded(world, decision):
    did, (pine, bandon) = decision()
    vote(world, "p1", did, {pine: 1, bandon: 2}, constraints=[{"kind": "date", "detail": "No Thursday travel"}])
    body = {"outcome_option_id": bandon, "rationale": "Only Bandon has twelve beds"}
    world.post("org", f"/api/decisions/{did}:finalize", body, 409)
    record = world.post("org", f"/api/decisions/{did}:finalize", {**body, "low_participation_reason": "Deposit due today"})
    assert record["overrode_result"] and record["unresolved_blockers"] == {"date": 1}
    assert "The vote favored Pinehurst" in record["trade_offs"]
    assert "organizer_detail" not in world.get("p2", f"/api/decisions/{did}")["record"]


def test_resolved_constraint_stops_blocking(world, decision):
    did, (pine, bandon) = decision()
    limits = [{"kind": "date", "detail": "No Thursday travel"}]
    vote(world, "p1", did, {pine: 1, bandon: 2}, constraints=limits)
    cid = world.get("org", f"/api/decisions/{did}")["organizer"]["constraints"][0]["id"]
    world.post("p2", f"/api/decisions/{did}/constraints/{cid}:resolve", {"reason": "Moved to Friday"}, 403)
    world.post("org", f"/api/decisions/{did}/constraints/{cid}:resolve", {"reason": "Travel moved to Friday"})
    assert world.get("p1", f"/api/decisions/{did}")["blockers"] == {}
    vote(world, "p1", did, {pine: 2, bandon: 1}, constraints=limits)
    assert world.get("p1", f"/api/decisions/{did}")["blockers"] == {}  # stays resolved after a revision


def test_reminders_reach_only_people_who_have_not_responded(world, decision):
    did, (pine, bandon) = decision()
    vote(world, "p1", did, {pine: 1, bandon: 2})
    assert world.post("org", f"/api/decisions/{did}:remind")["reminded"] == 11
    assert world.post("org", f"/api/decisions/{did}:remind")["reminded"] == 0  # once a day
    reminded = {e["user_id"] for e in world.db.scalars(select(OutboxEvent.payload)) if e.get("kind") == "decision_reminder"}
    assert str(world.users["p1"].id) not in reminded and str(world.users["guest"].id) not in reminded


def test_small_cohorts_are_suppressed(world, decision):
    did, (pine, bandon) = decision(reveal="live")
    vote(world, "cap", did, {pine: 1, bandon: 2}, reasons=[{"code": "accessibility"}])
    assert world.get("p1", f"/api/decisions/{did}/reasons?cohort=captain") == {"suppressed": True, "reasons": []}
    assert world.get("org", f"/api/decisions/{did}/reasons?cohort=captain")["reasons"][0]["code"] == "accessibility"


@pytest.mark.parametrize("who", ["guest", "spec", "outsider"])
def test_no_access_without_a_voting_role(world, decision, who):
    did, (pine, bandon) = decision()
    world.get(who, f"/api/decisions/{did}", 403)
    world.get(who, "/decisions", 403)
    vote(world, who, did, {pine: 1, bandon: 2}, expect=403, version=2)


@pytest.mark.parametrize("who,status", [("co", 403), ("fin", 403), ("cap", 403), ("p1", 403)])
def test_only_the_organizer_finalizes(world, decision, who, status):
    did, (pine, _) = decision()
    world.post(who, f"/api/decisions/{did}:finalize", {"outcome_option_id": pine, "rationale": "Because I said so"}, status)


def test_preference_profile_requires_consent_and_can_be_erased(world):
    items = [{"key": "room", "value": "Single"}]
    world.call("PUT", "p1", "/api/preferences/me", 422, json={"consent": False, "items": items})
    world.call("PUT", "p1", "/api/preferences/me", 200, json={"consent": True, "items": items})
    assert world.get("p1", "/api/preferences/me")["items"][0]["value"] == "Single"
    assert world.get("p2", "/api/preferences/me")["items"] == []
    world.call("DELETE", "p1", "/api/preferences/me", 204)
    assert world.get("p1", "/api/preferences/me")["consent"] is False


def test_concurrent_votes_leave_one_active_response(integration_engine):
    """Real parallel transactions, outside the rollback fixture."""
    from sqlalchemy import delete, func
    from sqlalchemy.orm import sessionmaker

    from app.database.models import Group, GroupMembership, Trip, TripParticipant, User
    from app.modules.decisions import models, service
    from app.modules.decisions.schemas import DecisionCreate, OptionCreate, VoteIn

    Session = sessionmaker(bind=integration_engine, expire_on_commit=False, autoflush=False)
    with Session() as db:
        user = User(email=f"race-{datetime.now().timestamp()}@example.com", password_hash="x", first_name="R",
                    last_name="ace", time_zone="UTC", is_active=True, is_email_verified=True)
        db.add(user); db.flush()
        group = Group(name="Race", created_by=user.id, is_active=True)
        db.add(group); db.flush()
        trip = Trip(group_id=group.id, name="Race", created_by=user.id, status="planning", currency="USD", is_active=True)
        db.add(trip); db.flush()
        db.add(TripParticipant(trip_id=trip.id, user_id=user.id, role="organizer", rsvp_status="confirmed", is_active=True))
        db.commit()
        did = service.create_decision(db, trip.id, DecisionCreate(title="Race", method="single", deadline=soon(), time_zone="UTC"), user.id)
        ids = [service.add_option(db, trip.id, OptionCreate(decision_id=did, title=t, kind="course", source_name="Test"), user.id) for t in ("One", "Two")]
        service.open_voting(db, did, user.id)

    def cast(i):
        with Session() as db:
            service.submit_vote(db, did, VoteIn(options_version=2, ballot={ids[i % 2]: True}), user.id)

    try:
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(cast, range(16)))
        with Session() as db:
            rows = db.scalars(select(VoteResponse).where(VoteResponse.decision_id == did)).all()
            assert sorted(r.revision for r in rows) == list(range(1, 17))
            assert sum(r.is_current for r in rows) == 1
    finally:
        with integration_engine.begin() as c:
            from sqlalchemy import text
            c.execute(text("ALTER TABLE decision_option_versions DISABLE TRIGGER USER"))
            c.execute(text("ALTER TABLE vote_responses DISABLE TRIGGER USER"))
            c.execute(delete(models.VoteResponse).where(models.VoteResponse.decision_id == did))
            c.execute(delete(models.DecisionOptionVersion).where(models.DecisionOptionVersion.option_id.in_(ids)))
            c.execute(text("ALTER TABLE decision_option_versions ENABLE TRIGGER USER"))
            c.execute(text("ALTER TABLE vote_responses ENABLE TRIGGER USER"))
            c.execute(delete(models.DecisionOption).where(models.DecisionOption.decision_id == did))
            c.execute(delete(models.Decision).where(models.Decision.id == did))
            c.execute(delete(TripParticipant).where(TripParticipant.trip_id == trip.id))
            c.execute(delete(Trip).where(Trip.id == trip.id)); c.execute(delete(Group).where(Group.id == group.id))
            c.execute(delete(User).where(User.id == user.id))


def test_a_finished_trip_never_says_voting_is_still_open(world, decision):
    did, _ = decision()
    for status in ("confirmed", "in_progress", "completed"):
        world.call("PATCH", "org", "/status", 200, json={"status": status})
    seen = world.get("p1", f"/api/decisions/{did}")
    assert not seen["is_open"] and not seen["can"]["vote"] and not seen["can"]["suggest"]
    assert [d["is_open"] for d in world.get("p1", "/decisions")] == [False]
