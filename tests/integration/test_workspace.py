"""Trip assumptions, documents, group reuse, notification settings, game definitions and support actions."""


from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
import pytest

from app.modules.audit.models import AuditEvent
from app.modules.games.definitions import DEFINITIONS
from app.modules.games.engine import ENGINE_VERSION, GAME_TYPES
from app.modules.notifications import email
from app.modules.notifications.models import OutboxEvent
from app.modules.notifications.service import notify
from app.workers.runner import MAX_ATTEMPTS, process_outbox
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401

PRIVATE = ("guest", "spec", "outsider")


def url(world, tail):
    return f"/api/trips/{world.trip_id}{tail}"


def test_assumptions_show_what_is_missing_and_keep_origins_private(world):
    before = world.get("p1", url(world, "/assumptions"))
    assert "Budget per golfer" in before["missing"] and before["origins"] is None and not before["can_edit"]
    world.call("PUT", "p1", url(world, "/assumptions"), 403, json={"budget_per_person": "10"})
    saved = world.call("PUT", "org", url(world, "/assumptions"), 200, json={"budget_per_person": "1500.00", "trip_character": "Relaxed, walkable"}).json()
    assert saved["budget_per_person"] == "1500.00" and "Budget per golfer" not in saved["missing"]
    world.call("PUT", "p1", url(world, "/origin/me"), 200, json={"origin": "Raleigh"})
    assert world.get("p1", url(world, "/assumptions"))["my_origin"] == "Raleigh"
    assert "Raleigh" not in world.call("GET", "p2", url(world, "/assumptions"), 200).text
    assert world.get("org", url(world, "/assumptions"))["origins"] == [{"origin": "Raleigh", "count": 1}]
    for who in PRIVATE:
        world.get(who, url(world, "/assumptions"), 403)


def test_documents_are_planner_managed_and_never_reach_guests(world):
    body = {"title": "Cottage rules", "url": "https://example.com/rules.pdf"}
    world.post("p1", url(world, "/documents"), body, 403)
    world.post("org", url(world, "/documents"), {**body, "url": "javascript:alert(1)"}, 422)
    did = world.post("org", url(world, "/documents"), body, 201)["id"]
    assert [d["title"] for d in world.get("p1", url(world, "/documents"))] == ["Cottage rules"]
    for who in PRIVATE:
        world.get(who, url(world, "/documents"), 403)
    world.call("DELETE", "org", url(world, f"/documents/{did}"), 204)
    assert world.get("p1", url(world, "/documents")) == []


def test_group_history_counts_returning_golfers_and_keeps_house_rules(world):
    group = world.get("org", url(world, ""))["group_id"]
    path = f"/api/groups/{group}"
    world.call("PUT", "p1", f"{path}/house-rules", 403, json={"house_rules": "Winner buys"})
    saved = world.call("PUT", "org", f"{path}/house-rules", 200, json={"house_rules": "Winner buys dinner"}).json()
    assert saved["house_rules"] == "Winner buys dinner" and saved["measures"]["trips"] == 1
    assert saved["measures"]["returning_golfers"] == 0
    world.get("outsider", f"{path}/history", 403)


def test_house_rules_keep_their_layout_and_only_leads_change_them(world):
    group = world.get("org", url(world, ""))["group_id"]
    path = f"/api/groups/{group}"
    rules = "1. Winner buys.\n2. Pairings rotate:\n   a) daily\n\n3. No mulligans."
    world.call("PUT", "org", f"{path}/house-rules", 200, json={"house_rules": rules})
    for who in ("org", "co", "p1"):
        seen = world.get(who, f"{path}/history")
        assert seen["house_rules"] == rules and seen["can_edit"] is (who != "p1")
    for who in ("p1", "guest", "outsider"):
        world.call("PUT", who, f"{path}/house-rules", 403, json={"house_rules": "Changed"})

    saved = lambda: len(world.db.scalars(select(AuditEvent).where(AuditEvent.action == "group.house_rules_saved",  # noqa: E731
                                                                  AuditEvent.object_id == group)).all())
    before = saved()
    world.call("PUT", "co", f"{path}/house-rules", 200, json={"house_rules": rules})
    assert saved() == before  # a repeated submission is not a second change
    world.call("PUT", "co", f"{path}/house-rules", 422, json={"house_rules": "x" * 4001})
    assert world.get("p1", f"{path}/history")["house_rules"] == rules


def test_muted_notices_stay_in_the_app_but_are_not_emailed(world, monkeypatch):
    sent = []
    monkeypatch.setattr(email, "send", lambda to, subject, body: sent.append(subject))
    world.call("PUT", "p1", "/api/settings/notifications", 200, json={"email": True, "muted": ["payments"]})
    notify(world.db, [world.users["p1"].id], "payment", "Money notice", "x")
    notify(world.db, [world.users["p1"].id], "itinerary", "Plan notice", "x")
    world.db.commit()
    while process_outbox(world.db):
        pass
    assert "Plan notice" in sent and "Money notice" not in sent
    titles = [n["title"] for n in world.get("p1", "/api/notifications")["items"]]
    assert {"Money notice", "Plan notice"} <= set(titles)
    settings = world.get("p1", "/api/settings")
    assert settings["plan"]["billing_enabled"] is False and settings["operations"] is False


def test_every_game_has_a_stored_definition_that_cannot_be_changed(world):
    rows = world.get("p1", "/api/game-definitions")
    current = {d["type"]: d for d in rows if d["version"] == ENGINE_VERSION}
    assert set(current) == set(GAME_TYPES)
    assert {t: d["rules"] for t, d in current.items()} == {t: rules for t, (_, rules) in DEFINITIONS.items()}
    for statement in ("update game_definition_versions set name = 'x'", "delete from game_definition_versions", "truncate game_definition_versions"):
        with pytest.raises(DBAPIError, match="append-only"):
            with world.db.begin_nested():
                world.db.execute(text(statement))


def test_support_can_retry_a_failed_delivery_and_nothing_else(world):
    event = OutboxEvent(topic="email", payload={"to": "x@example.com", "subject": "s", "body": "b"}, attempts=MAX_ATTEMPTS, last_error="OSError")
    world.db.add(event)
    world.db.commit()
    path = f"/api/operations/notifications/{event.id}:retry"
    reason = {"reason": "Mail server was down this morning"}
    world.post("org", path, reason, 403)
    world.users["outsider"].platform_role = "operations"
    world.db.commit()
    listed = world.get("outsider", "/api/operations/notifications/failed")
    assert str(event.id) in [e["id"] for e in listed] and "x@example.com" not in str(listed)
    world.post("outsider", path, {"reason": "short"}, 422)
    world.post("outsider", path, reason, 204)
    world.db.refresh(event)
    assert event.attempts == 0
    world.post("outsider", path, reason, 409)
    logged = world.db.scalars(select(AuditEvent).where(AuditEvent.action == "support.notification_retried",
                                                       AuditEvent.object_id == str(event.id))).one()
    assert logged.actor_id == world.users["outsider"].id
    assert world.get("outsider", "/api/operations/actions")[0]["action"] == "support.notification_retried"
    assert "alerts_since_start" in world.get("outsider", "/api/operations/health")
