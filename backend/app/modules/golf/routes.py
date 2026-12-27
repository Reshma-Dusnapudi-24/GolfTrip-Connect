from uuid import UUID

from fastapi import APIRouter, Query

from app.core.api import DB, CurrentUser
from app.modules.golf import schemas as s
from app.modules.golf import service

router = APIRouter(tags=["Golf"])


@router.get("/trips/{trip_id}/courses")
def courses(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_courses(db, trip_id, user.id)


@router.post("/trips/{trip_id}/courses", status_code=201)
def create_course(trip_id: UUID, data: s.CourseIn, db: DB, user: CurrentUser) -> dict:
    return service.create_course(db, trip_id, data, user.id)


@router.post("/courses/{course_id}/versions", status_code=201)
def course_version(course_id: UUID, data: s.ScorecardIn, db: DB, user: CurrentUser) -> dict:
    return service.add_course_version(db, course_id, data, user.id)


@router.get("/trips/{trip_id}/handicaps")
def handicaps(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_handicaps(db, trip_id, user.id)


@router.post("/trips/{trip_id}/handicaps", status_code=201)
def add_handicap(trip_id: UUID, data: s.HandicapIn, db: DB, user: CurrentUser) -> dict:
    return {"id": service.add_handicap(db, trip_id, data, user.id)}


@router.get("/trips/{trip_id}/rounds")
def rounds(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_rounds(db, trip_id, user.id)


@router.post("/trips/{trip_id}/rounds", status_code=201)
def create_round(trip_id: UUID, data: s.RoundIn, db: DB, user: CurrentUser) -> dict:
    return {"id": service.create_round(db, trip_id, data, user.id)}


@router.get("/trips/{trip_id}/leaderboard")
def leaderboard(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.leaderboard(db, trip_id, user.id)


@router.get("/rounds/{round_id}")
def get_round(round_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.get_round(db, round_id, user.id)


@router.post("/rounds/{round_id}/ruleset-versions", status_code=204)
def change_ruleset(round_id: UUID, data: s.RulesetChange, db: DB, user: CurrentUser) -> None:
    service.change_ruleset(db, round_id, data, user.id)


@router.post("/rounds/{round_id}:start", status_code=204)
def start(round_id: UUID, db: DB, user: CurrentUser) -> None:
    service.start_round(db, round_id, user.id)


@router.post("/rounds/{round_id}/score-events:sync")
def sync(round_id: UUID, data: s.SyncIn, db: DB, user: CurrentUser) -> dict:
    return service.sync_scores(db, round_id, data, user.id)


@router.get("/rounds/{round_id}/score-events")
def history(round_id: UUID, player_id: UUID, db: DB, user: CurrentUser, hole: int = Query(ge=1, le=18)) -> list[dict]:
    return service.score_history(db, round_id, player_id, hole, user.id)


@router.post("/score-conflicts/{conflict_id}:resolve")
def resolve(conflict_id: UUID, data: s.ResolveConflictIn, db: DB, user: CurrentUser) -> dict:
    return service.resolve_conflict(db, conflict_id, data, user.id)


@router.post("/rounds/{round_id}:finalize")
def finalize(round_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.finalize_round(db, round_id, user.id)


@router.post("/rounds/{round_id}:reopen", status_code=204)
def reopen(round_id: UUID, data: s.ReasonIn, db: DB, user: CurrentUser) -> None:
    service.reopen_round(db, round_id, data.reason, user.id)
