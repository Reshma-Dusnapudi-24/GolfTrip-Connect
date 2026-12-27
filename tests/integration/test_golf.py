"""Play: rounds, offline-safe scoring, conflicts, official results and the spectator view."""

import random
from uuid import uuid4

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app.modules.audit.models import AuditEvent
from app.core.api import utc_now
from app.modules.golf.models import ScoreEvent
from trip_api_fixtures import trip_api_client  # noqa: F401
from world import world  # noqa: F401
from test_finance import messages

PARS = [4, 4, 3, 5, 4, 4, 3, 4, 5, 4, 4, 3, 5, 4, 4, 3, 4, 5]
SI = [1, 3, 5, 7, 9, 11, 13, 15, 17, 2, 4, 6, 8, 10, 12, 14, 16, 18]
HOLES = [{"number": i + 1, "par": p, "stroke_index": s} for i, (p, s) in enumerate(zip(PARS, SI))]
CARD = {"source": "Synthetic test card", "is_synthetic": True, "holes": HOLES,
        "tees": [{"name": "White", "rating": "72.0", "slope": 113}]}
FOUR = {"p1": ("A", 1), "p2": ("B", 1), "p3": ("A", 2), "p4": ("B", 2)}
STROKE = {"key": "net", "type": "stroke", "title": "Net stroke play"}


def players(world, four=FOUR):
    return [{"participant_id": world.pid(n), "tee": "White", "team": t, "group": g} for n, (t, g) in four.items()]


@pytest.fixture
def golf(world):  # noqa: F811
    def make(games=(STROKE,), start=True, **extra):
        course = world.post("org", "/courses", CARD | {"name": "Test Links"}, 201)["id"]
        for n, index in zip(FOUR, ("0.0", "2.0", "0.0", "0.0")):
            world.post(n, "/handicaps", {"index": index, "source": "Club card", "method": "self_reported",
                                         "effective_date": "2026-01-01"}, 201)
        rid = world.post("org", "/rounds", {"name": "Day one", "course_id": course, "play_date": "2027-05-01",
                                            "players": players(world), "games": list(games), **extra}, 201)["id"]
        if start:
            world.post("org", f"/api/rounds/{rid}:start", None, 204)
        return rid
    return make


def event(world, name, hole, strokes, parents=(), **kw):
    return {"id": str(uuid4()), "player_id": world.pid(name), "hole": hole, "strokes": strokes, "parents": list(parents),
            "device_seq": hole, "recorded_at": utc_now().isoformat()} | kw


def sync(world, who, rid, *events, expect=200):
    return world.post(who, f"/api/rounds/{rid}/score-events:sync", {"device_id": f"device-{who}", "events": list(events)}, expect)


def statuses(response):
    return [(r["status"], r["code"]) for r in response["results"]]


def cell(round_, world, name, hole):
    return next((s for s in round_["scores"] if s["player_id"] == world.pid(name) and s["hole"] == hole), None)


def fill(world, rid, over=None):
    """Everyone makes par except the given {(name, hole): strokes}."""
    for scorer, names in (("p1", ("p1", "p2")), ("p3", ("p3", "p4"))):
        r = sync(world, scorer, rid, *[event(world, n, h["number"], (over or {}).get((n, h["number"]), h["par"]))
                                       for n in names for h in HOLES])
        assert {s for s, _ in statuses(r)} == {"accepted"}


# ---------------------------------------------------------------- setup rules

@pytest.mark.parametrize("change", [
    {"holes": HOLES[:17]}, {"holes": [*HOLES[:17], HOLES[0]]}, {"holes": [*HOLES[:17], HOLES[17] | {"stroke_index": 1}]},
    {"holes": []}, {"tees": []}, {"tees": CARD["tees"] * 2}])
def test_incomplete_or_duplicate_scorecards_are_refused(world, change):
    world.post("org", "/courses", CARD | {"name": "Bad"} | change, 422)


def test_a_round_keeps_its_scorecard_version(world, golf):
    rid = golf()
    course = world.get("p1", "/courses")[0]
    world.post("org", f"/api/courses/{course['id']}/versions", CARD | {"tees": [{"name": "Blue", "rating": "74.1", "slope": 140}]}, 201)
    assert world.get("p1", "/courses")[0]["version"] == 2
    assert world.get("p1", f"/api/rounds/{rid}")["course"]["version"] == 1


def test_handicaps_are_traceable_and_changes_by_others_need_a_reason(world, golf):
    rid = golf()
    body = {"index": "30.0", "source": "Organizer", "method": "adjusted", "effective_date": "2026-02-01", "participant_id": world.pid("p1")}
    world.post("p2", "/handicaps", body, 403)
    world.post("org", "/handicaps", body, 422)
    world.post("org", "/handicaps", body | {"adjustment_reason": "Recent form"}, 201)
    p1 = next(p for p in world.get("p1", f"/api/rounds/{rid}")["players"] if p["id"] == world.pid("p1"))
    assert p1["handicap_index"] == "0.0"  # the round keeps its snapshot
    assert p1["handicap_snapshot_id"] in {h["id"] for h in world.get("p1", "/handicaps")}
    assert "handicap" not in {a["kind"] for a in world.get("p1", "/actions")}
    assert "handicap" in {a["kind"] for a in world.get("p8", "/actions")}


def test_missing_handicaps_and_bad_teams_are_named(world, golf):
    golf()
    course = world.get("org", "/courses")[0]["id"]
    body = {"name": "Day two", "course_id": course, "play_date": "2027-05-02", "games": [STROKE]}
    more = players(world, FOUR | {"p5": ("", 2)})
    assert "P5 Golfer" in world.post("org", "/rounds", body | {"players": more}, 422)["detail"]
    match = {"key": "m", "type": "match", "title": "Match"}
    three = players(world, {"p1": ("A", 1), "p2": ("B", 1), "p3": ("C", 1)})
    world.post("org", "/rounds", body | {"players": three, "games": [match]}, 422)
    world.post("org", "/rounds", body | {"players": players(world, {"p1": ("", 1), "p2": ("B", 1)}), "games": [match]}, 422)
    for who in ("p1", "co", "spec"):
        world.post(who, "/rounds", body | {"players": players(world)}, 403)


# ---------------------------------------------------------------- scoring

def test_scores_are_stored_once_however_often_they_are_sent(world, golf):
    rid = golf()
    e = event(world, "p1", 1, 5)
    assert statuses(sync(world, "p1", rid, e)) == [("accepted", None)]
    assert statuses(sync(world, "p1", rid, e, e)) == [("duplicate", None)] * 2
    assert statuses(sync(world, "p1", rid, e | {"strokes": 3})) == [("rejected", "id_reused")]
    assert statuses(sync(world, "p2", rid, e)) == [("rejected", "id_reused")]
    assert world.db.scalar(select(func.count()).select_from(ScoreEvent)) == 1


def test_one_bad_entry_does_not_block_the_rest(world, golf):
    rid = golf()
    r = sync(world, "p1", rid, event(world, "p1", 1, 5), {"id": "junk"}, event(world, "p1", 19, 4), event(world, "p1", 2, 0),
             event(world, "p3", 1, 4), event(world, "p5", 1, 4), event(world, "p2", 1, None, result="picked_up"))
    assert statuses(r) == [("accepted", None), ("rejected", "malformed"), ("rejected", "malformed"), ("rejected", "malformed"),
                           ("rejected", "not_allowed"), ("rejected", "not_in_round"), ("accepted", None)]


def test_guests_spectators_and_strangers_cannot_score(world, golf):
    rid = golf()
    for who in ("guest", "spec", "outsider"):
        sync(world, who, rid, event(world, "p1", 1, 4), expect=403)
    world.get("guest", f"/api/rounds/{rid}")
    world.get("spec", f"/api/rounds/{rid}", 403)


def test_corrections_and_conflicts(world, golf):
    rid = golf()
    a, b = event(world, "p2", 1, 5), event(world, "p2", 1, 4)
    sync(world, "p1", rid, a)
    r = sync(world, "p2", rid, b)["round"]
    c = cell(r, world, "p2", 1)
    assert c["conflict"] and c["strokes"] is None and {h["strokes"] for h in c["heads"]} == {4, 5}
    assert "Two different scores for P2 Golfer on hole 1" in messages(world, "org")
    # p2 names p1's entry as replaced, but only its author or an organizer can replace it
    r = sync(world, "p2", rid, event(world, "p2", 1, 3, [a["id"], b["id"]]))["round"]
    assert cell(r, world, "p2", 1)["conflict"]
    url = f"/api/score-conflicts/{r['conflicts'][0]['id']}:resolve"
    world.post("p1", url, {"strokes": 4, "reason": "I remember it"}, 403)
    r = world.post("org", url, {"strokes": 4, "reason": "Agreed on the green"})
    assert cell(r, world, "p2", 1)["strokes"] == 4 and r["conflicts"] == []
    world.post("org", url, {"strokes": 4, "reason": "Agreed on the green"}, 409)
    history = world.get("p2", f"/api/rounds/{rid}/score-events?player_id={world.pid('p2')}&hole=1")
    assert [h["strokes"] for h in history] == [5, 4, 3, 4] and history[-1]["kind"] == "resolution"


def test_scorers_can_settle_it_between_themselves(world, golf):
    rid = golf()
    a = event(world, "p2", 1, 5)
    sync(world, "p1", rid, a)
    assert len(sync(world, "p2", rid, event(world, "p2", 1, 4))["round"]["conflicts"]) == 1
    r = sync(world, "p1", rid, event(world, "p2", 1, 4, [a["id"]]))["round"]
    assert r["conflicts"] == [] and cell(r, world, "p2", 1)["strokes"] == 4


def test_parents_must_belong_to_the_same_score(world, golf):
    rid = golf()
    a = event(world, "p1", 1, 5)
    sync(world, "p1", rid, a)
    assert statuses(sync(world, "p1", rid, event(world, "p1", 2, 4, [a["id"]]))) == [("rejected", "bad_parent")]


def test_two_phones_offline_all_day_lose_nothing(world, golf):
    """Shuffled, repeated, partly lost batches from two phones end with exactly the entered card."""
    rid, rng = golf(), random.Random(7)
    queues, expected = {"p1": [], "p2": []}, {}
    for who, target in (("p1", "p1"), ("p2", "p2")):
        for h in HOLES:
            first = event(world, target, h["number"], rng.randint(3, 8))
            queues[who].append(first)
            expected[(target, h["number"])] = first["strokes"]
            if rng.random() < 0.4:
                fix = event(world, target, h["number"], rng.randint(2, 9), [first["id"]])
                queues[who].append(fix)
                expected[(target, h["number"])] = fix["strokes"]
    for who, queue in queues.items():
        pending = {e["id"]: e for e in queue}
        while pending:
            batch = rng.sample(list(pending.values()), min(5, len(pending)))
            answers = sync(world, who, rid, *batch)["results"]
            if rng.random() < 0.5:
                continue  # the reply was lost, so the phone sends the same entries again
            for a in answers:
                assert a["status"] in ("accepted", "duplicate")
                pending.pop(a["id"])
    got = {(n, h): cell(world.get("p1", f"/api/rounds/{rid}"), world, n, h)["strokes"] for n, h in expected}
    assert got == expected
    assert world.db.scalar(select(func.count()).select_from(ScoreEvent)) == sum(map(len, queues.values()))


@pytest.mark.parametrize("statement", ["update score_events set strokes = 1", "delete from score_events",
                                       "update ruleset_versions set version = 9", "delete from handicap_snapshots"])
def test_the_database_refuses_to_rewrite_scores(world, golf, statement):
    sync(world, "p1", golf(), event(world, "p1", 1, 4))
    with pytest.raises(DBAPIError, match="append-only"), world.db.begin_nested():
        world.db.execute(text(statement))


# ---------------------------------------------------------------- rules and results

def test_rules_cannot_change_for_played_holes(world, golf):
    rid = golf()
    fill_first = [event(world, n, h, PARS[h - 1]) for n in ("p1", "p2") for h in (1, 2, 3)]
    sync(world, "p1", rid, *fill_first)
    body = {"players": players(world), "games": [STROKE | {"allowance": 50}], "reason": "Agreed to halve strokes"}
    url = f"/api/rounds/{rid}/ruleset-versions"
    assert "hole 4" in world.post("org", url, body | {"effective_from_hole": 3}, 409)["detail"]
    world.post("p1", url, body | {"effective_from_hole": 4}, 403)
    world.post("org", url, body | {"effective_from_hole": 4}, 204)
    assert "Rules changed from hole 4: Day one" in messages(world, "p1")
    r = world.get("p1", f"/api/rounds/{rid}")
    assert [v["effective_from_hole"] for v in r["ruleset"]["history"]] == [1, 4]
    # p2 plays off 2: a stroke on hole 1 under version 1, and none on hole 10 under version 2 (1 stroke)
    assert next(x for x in r["results"][0]["rows"] if x["id"] == world.pid("p2"))["to_par"] == -1


def test_finalize_needs_every_score_then_freezes_the_result(world, golf):
    games = [STROKE, {"key": "teams", "type": "team", "title": "Best ball"}, {"key": "skins", "type": "skins", "title": "Skins"},
             {"key": "match", "type": "match", "title": "Match"}, {"key": "nassau", "type": "nassau", "title": "Nassau"},
             {"key": "points", "type": "stableford", "title": "Stableford"}]
    rid = golf(games)
    assert "72 score(s) are missing" in world.post("org", f"/api/rounds/{rid}:finalize", None, 409)["detail"]
    fill(world, rid)
    world.post("p1", f"/api/rounds/{rid}:finalize", None, 403)
    r = world.post("org", f"/api/rounds/{rid}:finalize")
    results = {g["key"]: g for g in r["results"]}
    # everyone shoots 72; p2 has two strokes, on holes 1 and 10
    assert results["net"]["rows"][0]["label"] == "P2 Golfer"
    assert results["net"]["rows"][0]["value"] == 70 and results["points"]["rows"][0]["value"] == 38
    assert results["teams"]["winners"] == ["B"] and results["match"]["matches"][0]["text"] == "2 & 1"  # two up with one to play
    assert [m["text"] for m in results["nassau"]["matches"]] == ["1 up", "1 up", "2 & 1"]
    # skins: hole 1 worth 1, holes 2-9 tie and carry, hole 10 worth 9
    assert results["skins"]["rows"][0]["value"] == 10
    assert statuses(sync(world, "p1", rid, event(world, "p1", 1, 3))) == [("rejected", "round_finalized")]
    world.post("org", f"/api/rounds/{rid}:reopen", {"reason": "Wrong score on 18"}, 204)
    old = cell(world.get("p1", f"/api/rounds/{rid}"), world, "p1", 18)["heads"][0]["id"]
    sync(world, "p1", rid, event(world, "p1", 18, 2, [old]))
    again = world.post("org", f"/api/rounds/{rid}:finalize")
    assert next(g for g in again["results"] if g["key"] == "net")["rows"][0]["value"] == 69
    assert world.db.scalar(text("select count(*) from round_results")) == 2


def test_open_conflicts_block_final_results(world, golf):
    rid = golf()
    fill(world, rid)
    sync(world, "p2", rid, event(world, "p1", 5, 9))
    assert "P1 Golfer hole 5" in world.post("org", f"/api/rounds/{rid}:finalize", None, 409)["detail"]


def test_hidden_results_stay_hidden_until_final(world, golf):
    rid = golf(reveal="after_final")
    fill(world, rid)
    seen = world.get("p1", f"/api/rounds/{rid}")
    assert seen["results"] is None and {s["player_id"] for s in seen["scores"]} == {world.pid("p1"), world.pid("p2")}
    world.get("p1", f"/api/rounds/{rid}/score-events?player_id={world.pid('p3')}&hole=1", 403)
    assert world.get("spec", "/leaderboard")["rounds"][0]["games"] == []
    assert world.get("org", f"/api/rounds/{rid}")["results"]
    world.post("org", f"/api/rounds/{rid}:finalize")
    assert world.get("p1", f"/api/rounds/{rid}")["results"] and world.get("spec", "/leaderboard")["rounds"][0]["games"]


def test_spectators_see_results_and_nothing_that_identifies_anyone(world, golf):
    rid = golf()
    fill(world, rid)
    raw = world.call("GET", "spec", "/leaderboard", 200).text
    assert "Player 1" in raw and "Golfer" not in raw and "P2" not in raw and "@" not in raw and "handicap" not in raw
    for name in ("p1", "p2"):
        assert world.pid(name) not in raw and str(world.users[name].id) not in raw
    assert "P2 Golfer" in world.call("GET", "p1", "/leaderboard", 200).text
    world.get("outsider", "/leaderboard", 403)


def test_spectators_see_no_names_in_match_and_team_games_either(world, golf):  # noqa: F811
    rid = golf([{"key": "m", "type": "match", "title": "Match"}, {"key": "t", "type": "team", "title": "Best ball"},
                {"key": "s", "type": "skins", "title": "Skins"}])
    fill(world, rid, {("p1", 1): 3})
    raw = world.call("GET", "spec", "/leaderboard", 200).text
    assert "Golfer" not in raw and "Player " in raw
    for name in ("p1", "p2", "p3", "p4"):
        assert f"{name.title()} " not in raw and world.pid(name) not in raw and str(world.users[name].id) not in raw


def test_spectator_labels_number_only_the_people_who_play(world, golf):  # noqa: F811
    rid = golf()
    fill(world, rid)
    labels = [r["label"] for r in world.get("spec", "/leaderboard")["rounds"][0]["games"][0]["rows"]]
    assert sorted(labels) == ["Player 1", "Player 2", "Player 3", "Player 4"]


@pytest.mark.parametrize("reason,expected", [
    (None, 422), ("", 422), ("     ", 422), ("abcd", 422), ("  abc  ", 422), ("12345", 422),
    ("abcde", 201), ("a" * 1000, 201), ("a" * 1001, 422)])
def test_the_reason_for_another_golfers_handicap_is_checked_by_the_server(world, reason, expected):  # noqa: F811
    body = {"index": "12.0", "source": "Club card", "method": "official_index", "effective_date": "2026-02-01", "participant_id": world.pid("p1")}
    world.post("org", "/handicaps", body if reason is None else body | {"adjustment_reason": reason}, expected)
    assert len(world.get("p1", "/handicaps")) == (expected == 201)


def test_the_reason_is_kept_in_history_and_audit(world):  # noqa: F811
    body = {"index": "12.0", "source": "Club card", "method": "official_index", "effective_date": "2026-02-01", "participant_id": world.pid("p1")}
    world.post("org", "/handicaps", body | {"adjustment_reason": "  Card shown at check-in  "}, 201)
    world.post("org", "/handicaps", body | {"index": "10.0", "adjustment_reason": "Recent rounds"}, 201)
    world.post("p1", "/handicaps", {k: v for k, v in body.items() if k != "participant_id"}, 201)  # your own needs none
    history = world.get("p1", "/handicaps")
    assert sorted(h["adjustment_reason"] or "" for h in history) == ["", "Card shown at check-in", "Recent rounds"]
    recorded = world.db.scalars(select(AuditEvent).where(AuditEvent.action == "handicap.recorded")).all()
    assert {"Card shown at check-in", "Recent rounds"} <= {e.reason for e in recorded if e.scope == f"trip:{world.trip_id}"}
