from uuid import UUID

from fastapi import APIRouter

from app.core.api import DB, CurrentUser
from app.modules.decisions import service
from app.modules.decisions.schemas import (
    DeadlineIn, DecisionCreate, FinalizeIn, LateAction, OptionBase, OptionCreate, ReasonedIn, VoteIn,
)

router = APIRouter(tags=["Decisions"])


@router.get("/trips/{trip_id}/decisions")
def list_decisions(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_decisions(db, trip_id, user.id)


@router.post("/trips/{trip_id}/decisions", status_code=201)
def create_decision(trip_id: UUID, data: DecisionCreate, db: DB, user: CurrentUser) -> dict:
    return service.get_decision(db, service.create_decision(db, trip_id, data, user.id), user.id)


@router.post("/trips/{trip_id}/decision-options", status_code=201)
def add_option(trip_id: UUID, data: OptionCreate, db: DB, user: CurrentUser) -> dict:
    return {"id": service.add_option(db, trip_id, data, user.id)}


@router.post("/decisions/{decision_id}/suggestions", status_code=201)
def suggest(decision_id: UUID, data: OptionBase, db: DB, user: CurrentUser) -> dict:
    return {"id": service.suggest_option(db, decision_id, data, user.id)}


@router.post("/option-suggestions/{suggestion_id}:approve", status_code=201)
def approve(suggestion_id: UUID, data: LateAction, db: DB, user: CurrentUser) -> dict:
    return {"option_id": service.approve_suggestion(db, suggestion_id, data, user.id)}


@router.post("/option-suggestions/{suggestion_id}:decline", status_code=204)
def decline(suggestion_id: UUID, data: ReasonedIn, db: DB, user: CurrentUser) -> None:
    service.decline_suggestion(db, suggestion_id, data.reason, user.id)


@router.get("/decisions/{decision_id}")
def get_decision(decision_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.get_decision(db, decision_id, user.id)


@router.get("/decisions/{decision_id}/reasons")
def reasons(decision_id: UUID, db: DB, user: CurrentUser, option_id: UUID | None = None,
            cohort: str | None = None) -> dict:
    return service.reasons(db, decision_id, user.id, option_id, cohort)


@router.get("/decisions/{decision_id}/my-history")
def my_history(decision_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.my_history(db, decision_id, user.id)


@router.get("/decisions/{decision_id}/records")
def records(decision_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_records(db, decision_id, user.id)


@router.post("/decisions/{decision_id}/options/{option_id}:revise", status_code=204)
def revise_option(decision_id: UUID, option_id: UUID, data: OptionBase, db: DB, user: CurrentUser) -> None:
    service.revise_option(db, decision_id, option_id, data, user.id)


@router.post("/decisions/{decision_id}/options/{option_id}:withdraw", status_code=204)
def withdraw_option(decision_id: UUID, option_id: UUID, data: ReasonedIn, db: DB, user: CurrentUser) -> None:
    service.withdraw_option(db, decision_id, option_id, data.reason, user.id)


@router.post("/decisions/{decision_id}/votes", status_code=201)
def vote(decision_id: UUID, data: VoteIn, db: DB, user: CurrentUser) -> dict:
    return service.submit_vote(db, decision_id, data, user.id)


@router.post("/decisions/{decision_id}/constraints/{constraint_id}:resolve", status_code=204)
def resolve(decision_id: UUID, constraint_id: UUID, data: ReasonedIn, db: DB, user: CurrentUser) -> None:
    service.resolve_constraint(db, decision_id, constraint_id, data.reason, user.id)


@router.post("/decisions/{decision_id}:open", status_code=204)
def open_voting(decision_id: UUID, db: DB, user: CurrentUser) -> None:
    service.open_voting(db, decision_id, user.id)


@router.post("/decisions/{decision_id}:extend", status_code=204)
def extend(decision_id: UUID, data: DeadlineIn, db: DB, user: CurrentUser) -> None:
    service.extend(db, decision_id, data, user.id)


@router.post("/decisions/{decision_id}:reopen", status_code=204)
def reopen(decision_id: UUID, data: DeadlineIn, db: DB, user: CurrentUser) -> None:
    service.reopen(db, decision_id, data, user.id)


@router.post("/decisions/{decision_id}:close", status_code=204)
def close(decision_id: UUID, db: DB, user: CurrentUser) -> None:
    service.close(db, decision_id, user.id)


@router.post("/decisions/{decision_id}:remind")
def remind(decision_id: UUID, db: DB, user: CurrentUser) -> dict:
    return {"reminded": service.remind(db, decision_id, user.id)}


@router.post("/decisions/{decision_id}:finalize")
def finalize(decision_id: UUID, data: FinalizeIn, db: DB, user: CurrentUser) -> dict:
    return service.finalize(db, decision_id, data, user.id)
