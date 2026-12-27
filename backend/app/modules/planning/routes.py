from uuid import UUID

from fastapi import APIRouter

from app.core.api import DB, CurrentUser
from app.modules.planning import actions, service
from app.modules.planning import schemas as s

router = APIRouter(tags=["Planning"])


@router.get("/trips/{trip_id}/access")
def access(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.access(db, trip_id, user.id)


@router.get("/spectating")
def spectating(db: DB, user: CurrentUser) -> list[dict]:
    return service.spectating(db, user.id)


@router.get("/trips/{trip_id}/roster")
def roster(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.roster(db, trip_id, user.id)


@router.get("/trips/{trip_id}/actions")
def my_actions(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return actions.my_actions(db, trip_id, user.id)


@router.get("/trips/{trip_id}/actions/group")
def group_actions(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return actions.group_actions(db, trip_id, user.id)


@router.post("/trips/{trip_id}/actions:remind")
def remind(trip_id: UUID, data: s.ActionReminder, db: DB, user: CurrentUser) -> dict:
    return {"sent": actions.remind(db, trip_id, data.kind, data.participant_ids, user.id)}


@router.get("/trips/{trip_id}/itinerary")
def items(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_items(db, trip_id, user.id)


@router.post("/trips/{trip_id}/itinerary", status_code=201)
def create_item(trip_id: UUID, data: s.ItemIn, db: DB, user: CurrentUser) -> dict:
    return service.create_item(db, trip_id, data, user.id)


@router.put("/itinerary/{item_id}")
def update_item(item_id: UUID, data: s.ItemUpdate, db: DB, user: CurrentUser) -> dict:
    return service.update_item(db, item_id, data, user.id)


@router.post("/itinerary/{item_id}:cancel", status_code=204)
def cancel_item(item_id: UUID, data: s.CancelItem, db: DB, user: CurrentUser) -> None:
    service.cancel_item(db, item_id, data.reason, user.id)


@router.get("/itinerary/{item_id}/history")
def item_history(item_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.item_history(db, item_id, user.id)


@router.get("/trips/{trip_id}/resources")
def resources(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.list_resources(db, trip_id, user.id)


@router.post("/trips/{trip_id}/resources", status_code=201)
def create_resource(trip_id: UUID, data: s.ResourceIn, db: DB, user: CurrentUser) -> dict:
    return {"id": service.create_resource(db, trip_id, data, user.id)}


@router.put("/resources/{resource_id}", status_code=204)
def update_room(resource_id: UUID, data: s.ResourceIn, db: DB, user: CurrentUser) -> None:
    service.update_room(db, resource_id, data, user.id)


@router.put("/resources/{resource_id}/assignments", status_code=204)
def assign(resource_id: UUID, data: s.AssignmentsIn, db: DB, user: CurrentUser) -> None:
    service.assign(db, resource_id, data, user.id)


@router.delete("/resources/{resource_id}", status_code=204)
def remove_resource(resource_id: UUID, db: DB, user: CurrentUser) -> None:
    service.remove_resource(db, resource_id, user.id)


@router.get("/trips/{trip_id}/travel/me")
def my_travel(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.my_travel(db, trip_id, user.id)


@router.put("/trips/{trip_id}/travel/me")
def save_travel(trip_id: UUID, data: s.TravelIn, db: DB, user: CurrentUser) -> dict:
    return service.save_travel(db, trip_id, data, user.id)


@router.get("/trips/{trip_id}/travel")
def all_travel(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.all_travel(db, trip_id, user.id)
