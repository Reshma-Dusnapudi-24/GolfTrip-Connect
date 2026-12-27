from collections import Counter
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.trips.people import lock_trip, same_text
from app.core.api import conflict, denied, invalid, utc_now
from app.core.observability import alert
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.workspace.models import GameDefinitionVersion
from app.modules.games.engine import ENGINE_VERSION, PICKED_UP, course_handicap, evaluate, playing_handicap, strokes_received
from app.modules.golf.models import (
    CourseVersion, GolfCourse, GolfRound, HandicapSnapshot, RoundResult, RulesetVersion, ScoreConflict, ScoreEvent,
)
from app.modules.golf.schemas import (
    CourseIn, HandicapIn, ResolveConflictIn, RoundIn, RulesetChange, RulesIn, ScorecardIn, ScoreEventIn, SyncIn,
)
from app.modules.notifications.service import notify
from app.modules.scoring.projection import heads, known_scores, project
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import TripParticipant
from app.modules.trips.people import active_people, can, names_by_participant, participant_of, with_permission

LOCKED = {"completed", "closed", "cancelled"}


def _open_trip(db: Session, trip_id: UUID, user_id: UUID, permission: P):
    trip, me = require_trip_permission(db, user_id, trip_id, permission)
    if trip.status in LOCKED:
        raise conflict("This trip no longer accepts changes")
    return trip, me


# ---------------------------------------------------------------- courses and handicaps

def _present_course(course: GolfCourse, v: CourseVersion) -> dict:
    return {"id": course.id, "name": course.name, "location": course.location, "version": v.version, "source": v.source,
            "is_synthetic": v.is_synthetic, "holes": v.holes, "tees": v.tees, "par": sum(h["par"] for h in v.holes)}


def _latest_card(db: Session, course_id: UUID) -> CourseVersion:
    return db.scalar(select(CourseVersion).where(CourseVersion.course_id == course_id)
                     .order_by(CourseVersion.version.desc()).limit(1))


def list_courses(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    require_trip_permission(db, user_id, trip_id, P.GOLF_ROUND_VIEW)
    return [_present_course(c, _latest_card(db, c.id)) for c in
            db.scalars(select(GolfCourse).where(GolfCourse.trip_id == trip_id).order_by(GolfCourse.name))]


def _add_card(db: Session, course: GolfCourse, data: ScorecardIn, version: int, user_id: UUID) -> CourseVersion:
    card = CourseVersion(course_id=course.id, version=version, created_by=user_id,
                         **data.model_dump(mode="json", include={"source", "is_synthetic", "holes", "tees"}))
    db.add(card)
    db.flush()
    audit.record(db, user_id, "course.version_added", "course", course.id, trip_id=course.trip_id,
                 data={"version": version, "source": data.source})
    return card


def create_course(db: Session, trip_id: UUID, data: CourseIn, user_id: UUID) -> dict:
    _open_trip(db, trip_id, user_id, P.GOLF_ROUND_MANAGE)
    lock_trip(db, trip_id)
    if db.scalar(select(GolfCourse.id).where(GolfCourse.trip_id == trip_id, same_text(GolfCourse.name, data.name)).limit(1)):
        raise conflict("This course is already listed. Add a new version of its card instead.")
    course = GolfCourse(trip_id=trip_id, name=data.name, location=data.location)
    db.add(course)
    db.flush()
    card = _add_card(db, course, data, 1, user_id)
    db.commit()
    return _present_course(course, card)


def add_course_version(db: Session, course_id: UUID, data: ScorecardIn, user_id: UUID) -> dict:
    course = db.get(GolfCourse, course_id)
    if course is None:
        raise denied()
    _open_trip(db, course.trip_id, user_id, P.GOLF_ROUND_MANAGE)
    db.scalar(select(GolfCourse).where(GolfCourse.id == course_id).with_for_update())
    card = _add_card(db, course, data, _latest_card(db, course_id).version + 1, user_id)
    db.commit()
    return _present_course(course, card)


def _handicap(db: Session, participant_id: UUID, on: date) -> HandicapSnapshot | None:
    return db.scalar(select(HandicapSnapshot).where(
        HandicapSnapshot.participant_id == participant_id, HandicapSnapshot.effective_date <= on)
        .order_by(HandicapSnapshot.effective_date.desc(), HandicapSnapshot.created_at.desc()).limit(1))


def list_handicaps(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    require_trip_permission(db, user_id, trip_id, P.HANDICAP_MANAGE_OWN)
    names = names_by_participant(db, trip_id)
    rows = db.scalars(select(HandicapSnapshot).join(TripParticipant, TripParticipant.id == HandicapSnapshot.participant_id)
                      .where(TripParticipant.trip_id == trip_id)
                      .order_by(HandicapSnapshot.effective_date.desc(), HandicapSnapshot.created_at.desc()))
    return [{"id": h.id, "participant_id": h.participant_id, "name": names[h.participant_id], "index": h.index,
             "source": h.source, "method": h.method, "effective_date": h.effective_date,
             "adjustment_reason": h.adjustment_reason, "created_at": h.created_at} for h in rows]


def add_handicap(db: Session, trip_id: UUID, data: HandicapIn, user_id: UUID) -> UUID:
    _, me = _open_trip(db, trip_id, user_id, P.HANDICAP_MANAGE_OWN)
    target = data.participant_id or me.id
    if target != me.id:
        if not can(me, P.GOLF_ROUND_MANAGE):
            raise denied()
        if not can(participant_of(db, trip_id, target), P.SCORE_SUBMIT):
            raise invalid("Only golfers have handicaps")
    if (target != me.id or data.method == "adjusted") and not data.adjustment_reason:
        raise invalid("Give a reason when adjusting a handicap or setting someone else's")
    if data.effective_date > utc_now().date() + timedelta(days=1):  # a day of grace for time zones
        raise invalid("A handicap cannot take effect in the future")
    row = HandicapSnapshot(created_by=user_id, **(data.model_dump() | {"participant_id": target}))
    db.add(row)
    db.flush()
    audit.record(db, user_id, "handicap.recorded", "handicap", row.id, trip_id=trip_id, reason=data.adjustment_reason,
                 data={"participant_id": target, "index": data.index, "method": data.method})
    db.commit()
    return row.id


# ---------------------------------------------------------------- rounds and rulesets

def _round(db: Session, round_id: UUID, user_id: UUID, permission: P, lock: bool = False):
    row = db.get(GolfRound, round_id)
    if row is None:
        raise denied()
    trip, me = require_trip_permission(db, user_id, row.trip_id, permission)
    if lock:
        if trip.status in LOCKED:
            raise conflict("This trip no longer accepts changes")
        db.scalar(select(GolfRound).where(GolfRound.id == round_id).with_for_update()
                  .execution_options(populate_existing=True))
    return row, me


def _build_config(db: Session, trip_id: UUID, card: CourseVersion, data: RulesIn, play_date: date,
                  previous: dict | None = None) -> dict:
    """Freeze each player's strokes from the handicap snapshot in force on the day (GLF-002)."""
    tees, names = {t["name"]: t for t in card.tees}, names_by_participant(db, trip_id)
    golfers = {p.id for p, _ in active_people(db, trip_id) if can(p, P.SCORE_SUBMIT) and p.rsvp_status == "confirmed"}
    par, players, missing = sum(h["par"] for h in card.holes), {}, []
    for p in data.players:
        if p.participant_id not in golfers:
            raise invalid("Every player must be a confirmed golfer on this trip")
        if p.tee not in tees:
            raise invalid(f"Unknown tee: {p.tee}")
        kept = previous and previous["players"].get(str(p.participant_id))
        snapshot = db.get(HandicapSnapshot, UUID(kept["handicap_snapshot_id"])) if kept else \
            _handicap(db, p.participant_id, play_date)
        if snapshot is None:
            missing.append(names[p.participant_id])
            continue
        tee = tees[p.tee]
        players[str(p.participant_id)] = {
            "tee": p.tee, "team": p.team, "group": p.group, "handicap_snapshot_id": str(snapshot.id),
            "handicap_index": str(snapshot.index),
            "course_handicap": course_handicap(snapshot.index, tee["slope"], Decimal(tee["rating"]), par, len(card.holes))}
    if missing:
        raise invalid(f"No handicap on record for: {', '.join(sorted(missing))}")
    games = {}
    for g in data.games:
        ids = [str(p) for p in g.players] if g.players is not None else list(players)
        teams = Counter(players[p]["team"] for p in ids)
        if g.type in ("match", "nassau", "team") and ("" in teams or len(teams) < 2):
            raise invalid(f"{g.title}: put every player on a team")
        if g.type in ("match", "nassau") and len(teams) != 2:
            raise invalid(f"{g.title}: match play needs exactly two sides")
        if g.type == "nassau" and len(card.holes) != 18:
            raise invalid(f"{g.title}: a Nassau needs 18 holes")
        if g.type == "team" and (min(teams.values()) < g.count or g.mode == "aggregate" and len(set(teams.values())) != 1):
            raise invalid(f"{g.title}: teams must be the same size and large enough for the balls that count")
        if len(ids) < 2 and g.type in ("skins", "match"):
            raise invalid(f"{g.title}: needs at least two players")
        old = previous and previous["games"].get(g.key)
        if old and old["type"] != g.type:
            raise invalid(f"{g.title}: add a new game instead of changing the type of an existing one")
        games[g.key] = g.model_dump(mode="json", exclude={"key"}) | {"players": ids, "position": len(games)}
    return {"players": players, "games": games}


def create_round(db: Session, trip_id: UUID, data: RoundIn, user_id: UUID) -> UUID:
    _open_trip(db, trip_id, user_id, P.GOLF_RULESET_MANAGE)
    course = db.get(GolfCourse, data.course_id)
    if course is None or course.trip_id != trip_id:
        raise denied()
    card = _latest_card(db, course.id)
    lock_trip(db, trip_id)
    if db.scalar(select(GolfRound.id).where(GolfRound.trip_id == trip_id, same_text(GolfRound.name, data.name),
                                            GolfRound.play_date == data.play_date).limit(1)):
        raise conflict("A round with this name is already set for that day")
    config = _build_config(db, trip_id, card, data, data.play_date)
    row = GolfRound(trip_id=trip_id, course_version_id=card.id, name=data.name, play_date=data.play_date,
                    reveal=data.reveal, created_by=user_id)
    db.add(row)
    db.flush()
    db.add(RulesetVersion(round_id=row.id, version=1, effective_from_hole=1, config=config, created_by=user_id))
    audit.record(db, user_id, "round.created", "round", row.id, trip_id=trip_id, data={"course_version": card.version})
    db.commit()
    return row.id


def _versions(db: Session, round_id: UUID) -> list[RulesetVersion]:
    return list(db.scalars(select(RulesetVersion).where(RulesetVersion.round_id == round_id).order_by(RulesetVersion.version)))


def _rules(versions: list[RulesetVersion], holes: list[dict]) -> dict[int, dict]:
    return {h["number"]: [v for v in versions if v.effective_from_hole <= h["number"]][-1].config for h in holes}


def _players(configs) -> list[str]:
    return list(dict.fromkeys(p for c in configs for p in c["players"]))


def _tell_players(db: Session, row: GolfRound, title: str, body: str, skip: UUID) -> None:
    ids = {UUID(p) for v in _versions(db, row.id) for p in v.config["players"]}
    users = db.scalars(select(TripParticipant.user_id).where(TripParticipant.id.in_(ids), TripParticipant.is_active.is_(True)))
    notify(db, set(users) - {skip}, "golf", title, body, trip_id=row.trip_id, link=f"/trips/{row.trip_id}/play/{row.id}")


def _keep_played_holes(new: dict, earlier: list[dict]) -> None:
    """Once any hole has scores, how a game is decided and who is on which side stay as they were.
    Games are scored across all holes, so changing these would quietly rewrite the holes already played."""
    for old in earlier:
        for key, game in new["games"].items():
            was = old["games"].get(key)
            if was and any(was.get(f) != game.get(f) for f in ("type", "tie", "mode")):
                raise conflict(f"{game['title']}: scores exist, so add a new game instead of changing how this one is decided")
        for pid, player in new["players"].items():
            was = old["players"].get(pid)
            if was and was["team"] and was["team"] != player["team"]:
                raise conflict("Scores exist, so golfers stay on their teams")


def change_ruleset(db: Session, round_id: UUID, data: RulesetChange, user_id: UUID) -> None:
    row, _ = _round(db, round_id, user_id, P.GOLF_RULESET_MANAGE, lock=True)
    if row.status == "finalized":
        raise conflict("This round is final")
    card, versions = db.get(CourseVersion, row.course_version_id), _versions(db, round_id)
    played = db.scalar(select(func.max(ScoreEvent.hole)).where(ScoreEvent.round_id == round_id)) or 0
    if data.effective_from_hole <= played:
        raise conflict(f"Hole {played} already has scores, so new rules can start from hole {played + 1}"
                       if played < len(card.holes) else "Every hole already has scores, so the rules are fixed")
    if data.effective_from_hole > len(card.holes):
        raise invalid("That hole is not on this course")
    config = _build_config(db, row.trip_id, card, data, row.play_date, versions[-1].config)
    if played:
        _keep_played_holes(config, [v.config for v in versions])
    version = versions[-1].version + 1
    db.add(RulesetVersion(round_id=row.id, version=version, effective_from_hole=data.effective_from_hole, config=config,
                          reason=data.reason, created_by=user_id))
    audit.record(db, user_id, "ruleset.changed", "round", row.id, trip_id=row.trip_id, reason=data.reason,
                 data={"version": version, "effective_from_hole": data.effective_from_hole})
    _tell_players(db, row, f"Rules changed from hole {data.effective_from_hole}: {row.name}", data.reason, user_id)
    db.commit()


def _refresh_handicaps(db: Session, row: GolfRound, user_id: UUID) -> None:
    """A handicap corrected after setup applies, because nothing has been played yet (GLF-002)."""
    latest = _versions(db, row.id)[-1]
    card = db.get(CourseVersion, row.course_version_id)
    tees = {t["name"]: t for t in card.tees}
    par, players, changed = sum(h["par"] for h in card.holes), {}, False
    for pid, config in latest.config["players"].items():
        snapshot = _handicap(db, UUID(pid), row.play_date)
        if snapshot and str(snapshot.id) != config["handicap_snapshot_id"]:
            tee, changed = tees[config["tee"]], True
            config = config | {"handicap_snapshot_id": str(snapshot.id), "handicap_index": str(snapshot.index),
                               "course_handicap": course_handicap(snapshot.index, tee["slope"], Decimal(tee["rating"]), par, len(card.holes))}
        players[pid] = config
    if changed:
        db.add(RulesetVersion(round_id=row.id, version=latest.version + 1, effective_from_hole=1, created_by=user_id,
                              config=latest.config | {"players": players}, reason="Handicaps confirmed at the start"))
        db.flush()


def start_round(db: Session, round_id: UUID, user_id: UUID) -> None:
    row, _ = _round(db, round_id, user_id, P.GOLF_ROUND_MANAGE, lock=True)
    if row.status != "setup":
        raise conflict("This round has already started")
    _refresh_handicaps(db, row, user_id)
    row.status = "live"
    audit.record(db, user_id, "round.started", "round", row.id, trip_id=row.trip_id)
    _tell_players(db, row, f"{row.name} is open for scoring", "Open it once while online and you can score without signal.", user_id)
    db.commit()


# ---------------------------------------------------------------- scoring

def _events(db: Session, round_id: UUID, **cell) -> list[ScoreEvent]:
    return list(db.scalars(select(ScoreEvent).where(ScoreEvent.round_id == round_id)
                           .filter_by(**cell).order_by(ScoreEvent.seq)))


def _can_score(me: TripParticipant, rule: dict, player_id: str) -> bool:
    if can(me, P.GOLF_ROUND_MANAGE):
        return True
    mine = rule["players"].get(str(me.id))
    return mine is not None and can(me, P.SCORE_SUBMIT) and mine["group"] == rule["players"][player_id]["group"]


def _track_conflicts(db: Session, row: GolfRound, cells: set[tuple[UUID, int]], user_id: UUID, note: str) -> None:
    names = names_by_participant(db, row.trip_id)
    for player_id, hole in sorted(cells, key=str):
        clash = project(_events(db, row.id, player_id=player_id, hole=hole))[(str(player_id), hole)]["conflict"]
        task = db.scalar(select(ScoreConflict).where(
            ScoreConflict.round_id == row.id, ScoreConflict.player_id == player_id, ScoreConflict.hole == hole,
            ScoreConflict.resolved_at.is_(None)))
        if clash and task is None:
            task = ScoreConflict(round_id=row.id, player_id=player_id, hole=hole)
            db.add(task)
            db.flush()
            audit.record(db, user_id, "score.conflict_opened", "score_conflict", task.id, trip_id=row.trip_id, data={"hole": hole})
            notify(db, with_permission(db, row.trip_id, P.SCORE_RESOLVE_CONFLICT), "golf",
                   f"Two different scores for {names[player_id]} on hole {hole}", "Both are kept until you choose one.",
                   trip_id=row.trip_id, link=f"/trips/{row.trip_id}/play/{row.id}", dedupe=f"conflict:{task.id}")
        elif task and not clash:
            task.resolved_at, task.resolved_by, task.resolution = utc_now(), user_id, note
    db.flush()


def sync_scores(db: Session, round_id: UUID, data: SyncIn, user_id: UUID) -> dict:
    """Accepts scores in any order, any number of times. Every entry gets its own answer, and
    "accepted" or "duplicate" is only sent after the entry is safely stored (SCR-001)."""
    row, me = _round(db, round_id, user_id, P.SCORE_SYNC, lock=True)
    card = db.get(CourseVersion, row.course_version_id)
    rules = _rules(_versions(db, round_id), card.holes)
    results, touched = [], set()

    def answer(event_id, status, code=None, message=None):
        results.append({"id": event_id, "status": status, "code": code, "message": message})

    for raw in data.events:
        try:
            e = ScoreEventIn.model_validate(raw)
        except ValidationError:
            answer(raw.get("id"), "rejected", "malformed", "This score could not be read")
            continue
        stored = db.get(ScoreEvent, e.id)
        if stored is not None:
            same = (stored.round_id, stored.player_id, stored.hole, stored.result, stored.strokes, stored.actor_id,
                    stored.kind, sorted(stored.parents)) == (
                row.id, e.player_id, e.hole, e.result, e.strokes, user_id, "score", sorted(map(str, e.parents)))
            answer(e.id, *(("duplicate",) if same else ("rejected", "id_reused", "This ID belongs to a different score")))
            continue
        rule, pid = rules.get(e.hole), str(e.player_id)
        parents = list(db.scalars(select(ScoreEvent).where(ScoreEvent.id.in_(e.parents)))) if e.parents else []
        if row.status != "live":
            answer(e.id, "rejected", f"round_{row.status}", "This round is final" if row.status == "finalized" else "This round has not started")
        elif rule is None or pid not in rule["players"]:
            answer(e.id, "rejected", "not_in_round", "That player and hole are not part of this round")
        elif not _can_score(me, rule, pid):
            answer(e.id, "rejected", "not_allowed", "You can only score players in your own group")
        elif any((x.round_id, x.player_id, x.hole) != (row.id, e.player_id, e.hole) for x in parents):
            answer(e.id, "rejected", "bad_parent", "A correction must be for the same player and hole")
        else:
            db.add(ScoreEvent(id=e.id, round_id=row.id, player_id=e.player_id, hole=e.hole, kind="score", result=e.result,
                              strokes=e.strokes, parents=[str(p) for p in e.parents], device_id=data.device_id,
                              device_seq=e.device_seq, recorded_at=e.recorded_at, actor_id=user_id))
            db.flush()
            touched.add((e.player_id, e.hole))
            answer(e.id, "accepted")
    _track_conflicts(db, row, touched, user_id, "Scorers agreed")
    if touched:
        audit.record(db, user_id, "scores.synced", "round", row.id, trip_id=row.trip_id,
                     data={"accepted": sum(r["status"] == "accepted" for r in results), "device": data.device_id})
    db.commit()
    return {"results": results, "round": get_round(db, round_id, user_id)}


def resolve_conflict(db: Session, conflict_id: UUID, data: ResolveConflictIn, user_id: UUID) -> dict:
    task = db.get(ScoreConflict, conflict_id)
    if task is None:
        raise denied()
    row, _ = _round(db, task.round_id, user_id, P.SCORE_RESOLVE_CONFLICT, lock=True)
    db.refresh(task)
    if task.resolved_at:
        raise conflict("This was already settled")
    if (data.result == "strokes") != (data.strokes is not None):
        raise invalid("Enter the number of strokes")
    current = heads(_events(db, row.id, player_id=task.player_id, hole=task.hole))
    db.add(ScoreEvent(id=uuid4(), round_id=row.id, player_id=task.player_id, hole=task.hole, kind="resolution",
                      result=data.result, strokes=data.strokes, parents=[str(e.id) for e in current], device_id="server",
                      device_seq=0, recorded_at=utc_now(), reason=data.reason, actor_id=user_id))
    db.flush()
    _track_conflicts(db, row, {(task.player_id, task.hole)}, user_id, data.reason)
    audit.record(db, user_id, "score.conflict_resolved", "score_conflict", task.id, trip_id=row.trip_id, reason=data.reason,
                 data={"hole": task.hole, "result": data.result, "strokes": data.strokes})
    db.commit()
    return get_round(db, row.id, user_id)


def score_history(db: Session, round_id: UUID, player_id: UUID, hole: int, user_id: UUID) -> list[dict]:
    row, me = _round(db, round_id, user_id, P.GOLF_ROUND_VIEW)
    if row.reveal == "after_final" and row.status != "finalized" and not can(me, P.GOLF_ROUND_MANAGE) and player_id != me.id:
        raise denied()
    who = {u.id: f"{u.first_name} {u.last_name}" for _, u in active_people(db, row.trip_id)}
    return [{"id": e.id, "kind": e.kind, "result": e.result, "strokes": e.strokes, "parents": e.parents, "reason": e.reason,
             "by": who.get(e.actor_id, "Former member"), "device_id": e.device_id, "recorded_at": e.recorded_at,
             "received_at": e.created_at} for e in _events(db, round_id, player_id=player_id, hole=hole)]


# ---------------------------------------------------------------- results

def _calculate(db: Session, row: GolfRound) -> tuple[CourseVersion, list[RulesetVersion], dict, list[dict]]:
    card, versions = db.get(CourseVersion, row.course_version_id), _versions(db, row.id)
    cells = project(_events(db, row.id))
    try:
        results = evaluate(card.holes, _rules(versions, card.holes), known_scores(cells, PICKED_UP))
    except Exception:
        alert("calculation_failure", round_id=str(row.id), engine_version=ENGINE_VERSION)
        raise
    return card, versions, cells, results


def _official(db: Session, round_id: UUID) -> RoundResult | None:
    return db.scalar(select(RoundResult).where(RoundResult.round_id == round_id).order_by(RoundResult.number.desc()).limit(1))


def list_rounds(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    require_trip_permission(db, user_id, trip_id, P.GOLF_ROUND_VIEW)
    rows = db.execute(select(GolfRound, GolfCourse.name).join(CourseVersion, CourseVersion.id == GolfRound.course_version_id)
                      .join(GolfCourse, GolfCourse.id == CourseVersion.course_id).where(GolfRound.trip_id == trip_id)
                      .order_by(GolfRound.play_date, GolfRound.created_at))
    return [{"id": r.id, "name": r.name, "course": course, "play_date": r.play_date, "status": r.status} for r, course in rows]


def get_round(db: Session, round_id: UUID, user_id: UUID) -> dict:
    """Everything a phone needs to score this round without a connection."""
    row, me = _round(db, round_id, user_id, P.GOLF_ROUND_VIEW)
    card, versions, cells, results = _calculate(db, row)
    if row.status == "finalized":
        results = _official(db, row.id).results
    rules, manager = _rules(versions, card.holes), can(me, P.GOLF_ROUND_MANAGE)
    names, latest = names_by_participant(db, row.trip_id), versions[-1].config
    hidden = row.reveal == "after_final" and row.status != "finalized" and not manager
    my_group = latest["players"].get(str(me.id), {}).get("group")
    course = db.get(GolfCourse, card.course_id)
    players = []
    for pid in _players(v.config for v in versions):
        info = latest["players"].get(pid)
        config = info or next(v.config["players"][pid] for v in versions if pid in v.config["players"])
        full = playing_handicap(config["course_handicap"], 100)
        players.append({"id": pid, "name": names[UUID(pid)], "withdrawn": info is None, **config,
                        "strokes_received": {h["number"]: strokes_received(full, h["stroke_index"], len(card.holes)) for h in card.holes},
                        "can_score": row.status == "live" and info is not None and _can_score(me, latest, pid),
                        # Known before the start, so a phone with no signal can still take scores once play begins.
                        "may_score": info is not None and _can_score(me, latest, pid)})
    players.sort(key=lambda p: (p["group"], p["team"], p["name"]))
    visible = {p["id"] for p in players if not hidden or p["group"] == my_group and my_group is not None}
    return {
        "scorable": any(p["may_score"] for p in players),
        "id": row.id, "trip_id": row.trip_id, "name": row.name, "play_date": row.play_date, "status": row.status,
        "reveal": row.reveal, "results_hidden": hidden, "me": me.id, "my_user_id": user_id,
        "course": _present_course(course, card), "players": players,
        "ruleset": {"version": versions[-1].version, "games": latest["games"],
                    "history": [{"version": v.version, "effective_from_hole": v.effective_from_hole, "reason": v.reason,
                                 "at": v.created_at} for v in versions]},
        "scores": [{"player_id": pid, "hole": hole, "result": c["result"], "strokes": c["strokes"], "conflict": c["conflict"],
                    "heads": [{"id": e.id, "actor_id": e.actor_id, "result": e.result, "strokes": e.strokes} for e in c["heads"]]}
                   for (pid, hole), c in sorted(cells.items()) if pid in visible],
        "results": None if hidden else _named(results, names),
        "official": row.status == "finalized",
        "conflicts": [{"id": t.id, "player_id": t.player_id, "name": names[t.player_id], "hole": t.hole}
                      for t in db.scalars(select(ScoreConflict).where(
                          ScoreConflict.round_id == row.id, ScoreConflict.resolved_at.is_(None)).order_by(ScoreConflict.hole))
                      if str(t.player_id) in visible],
        "missing": [] if row.status != "live" else [
            {"player_id": p, "hole": n} for n, rule in rules.items() for p in rule["players"]
            if p in visible and (cells.get((p, n)) is None or cells[(p, n)]["result"] == "cleared")],
        "can": {"manage": manager, "rules": can(me, P.GOLF_RULESET_MANAGE), "resolve": can(me, P.SCORE_RESOLVE_CONFLICT),
                "finalize": can(me, P.SCORE_FINALIZE)},
    }


def _named(results: list[dict], names: dict[UUID, str]) -> list[dict]:
    def label(row):
        return names[UUID(row["id"])] if row["members"] == [row["id"]] else f"Team {row['id']}"
    return [r | {"rows": [x | {"label": label(x), "member_names": [names[UUID(m)] for m in x["members"]]} for x in r["rows"]]}
            for r in results]


def _definitions(db: Session, results: list[dict]) -> dict[str, str]:
    """The stored definition each game was scored under."""
    rows = db.scalars(select(GameDefinitionVersion).where(GameDefinitionVersion.version == ENGINE_VERSION))
    known = {d.type: str(d.id) for d in rows}
    return {r["type"]: known[r["type"]] for r in results}


def finalize_round(db: Session, round_id: UUID, user_id: UUID) -> dict:
    row, _ = _round(db, round_id, user_id, P.SCORE_FINALIZE, lock=True)
    if row.status != "live":
        raise conflict("Only a round in progress can be finalized")
    card, versions, cells, results = _calculate(db, row)
    names, rules = names_by_participant(db, row.trip_id), _rules(versions, card.holes)
    clashes = [f"{names[UUID(p)]} hole {h}" for (p, h), c in sorted(cells.items()) if c["conflict"]]
    if clashes:
        raise conflict(f"Settle the conflicting scores first: {', '.join(clashes)}")
    known = known_scores(cells, PICKED_UP)
    gaps = [f"{names[UUID(p)]} hole {n}" for n, rule in rules.items() for p in rule["players"] if (p, n) not in known]
    if gaps:
        raise conflict(f"{len(gaps)} score(s) are missing, starting with {gaps[0]}")
    last = _official(db, row.id)
    result = RoundResult(
        round_id=row.id, number=last.number + 1 if last else 1, results=results, actor_id=user_id,
        basis={"engine_version": ENGINE_VERSION, "game_definitions": _definitions(db, results), "course_version_id": str(card.id), "ruleset_versions": [str(v.id) for v in versions],
               "last_event_seq": max((e.seq for e in _events(db, row.id)), default=0),
               "scores": [[p, h, s] for (p, h), s in sorted(known.items())]})
    db.add(result)
    row.status = "finalized"
    db.flush()
    audit.record(db, user_id, "round.finalized", "round", row.id, trip_id=row.trip_id, data={"result": result.id, "number": result.number})
    _tell_players(db, row, f"Final results: {row.name}", "The organizer confirmed the results.", user_id)
    db.commit()
    return get_round(db, round_id, user_id)


def reopen_round(db: Session, round_id: UUID, reason: str, user_id: UUID) -> None:
    row, _ = _round(db, round_id, user_id, P.SCORE_FINALIZE, lock=True)
    if row.status != "finalized":
        raise conflict("Only a final round can be reopened")
    row.status = "live"
    audit.record(db, user_id, "round.reopened", "round", row.id, trip_id=row.trip_id, reason=reason)
    _tell_players(db, row, f"Reopened for a correction: {row.name}", reason, user_id)
    db.commit()


def leaderboard(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    """Safe for spectators: positions and scores under "Player 1", "Player 2" labels, with no identity (BR-14).
    Showing any part of a name to spectators waits for the client's decision."""
    trip, me = require_trip_permission(db, user_id, trip_id, P.GAME_VIEW)
    names, full = names_by_participant(db, trip_id), can(me, P.GOLF_ROUND_VIEW)
    played = db.scalars(select(GolfRound).where(GolfRound.trip_id == trip_id, GolfRound.status != "setup")
                        .order_by(GolfRound.play_date.desc(), GolfRound.created_at.desc())).all()
    if not full:
        # Numbered by random ID, so a label stays put and says nothing about who it is. Only people who
        # play are numbered, so a field of twelve reads Player 1 to Player 12.
        in_play = sorted({UUID(p) for row in played for v in _versions(db, row.id) for p in v.config["players"]})
        names = {k: f"Player {n}" for n, k in enumerate(in_play, 1)}
    rounds = []
    for row in played:
        final = row.status == "finalized"
        hidden = row.reveal == "after_final" and not final and not can(me, P.GOLF_ROUND_MANAGE)
        results = [] if hidden else _named(_official(db, row.id).results if final else _calculate(db, row)[3], names)
        rounds.append({"name": row.name, "play_date": row.play_date, "status": row.status, "results_hidden": hidden, "games": [
            {"title": r["title"], "type": r["type"], "status": r["status"], "matches": [
                {"name": m["name"], "leader": m["leader"], "text": m["text"]} for m in r.get("matches", [])],
             "rows": [{k: x[k] for k in ("label", "member_names", "position", "tied", "value", "to_par", "thru", "no_result")}
                      for x in r["rows"]]} for r in results]})
    return {"trip_name": trip.name, "rounds": rounds}


