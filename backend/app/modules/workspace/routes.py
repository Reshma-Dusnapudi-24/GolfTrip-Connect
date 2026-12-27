"""Trip assumptions, documents, group history, notification settings, plan and game definitions."""

from collections import Counter
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field, HttpUrl
from sqlalchemy import func, select

from app.modules.trips.people import lock_trip
from app.core.validation import Label
from app.core.api import DB, CurrentUser, RequestModel, conflict, denied
from app.core.config import settings
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.authorization.service import require_group_permission
from app.modules.decisions.models import Decision
from app.modules.groups.models import Group
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import Trip, TripParticipant
from app.modules.trips.people import active_people, can, display_name
from app.modules.workspace.models import GameDefinitionVersion, NotificationPreference, TripDocument

router = APIRouter(tags=["Workspace"])
LOCKED = ("completed", "closed", "cancelled")
CATEGORIES = ("decisions", "payments", "itinerary", "golf", "invitations", "reminders")


class AssumptionsIn(RequestModel):
    budget_per_person: Annotated[Decimal | None, Field(ge=0, le=1_000_000, decimal_places=2)] = None
    trip_character: Annotated[str | None, Field(max_length=200)] = None
    proposed_origins: Annotated[str | None, Field(max_length=300)] = None


class OriginIn(RequestModel):
    origin: Annotated[str | None, Field(max_length=120)] = None


class DocumentIn(RequestModel):
    title: Label = Field(min_length=2, max_length=150)
    url: HttpUrl
    note: Annotated[str | None, Field(max_length=500)] = None


class RulesIn(RequestModel):
    house_rules: str = Field(max_length=4000)


class NotificationIn(RequestModel):
    email: bool
    muted: list[Literal[CATEGORIES]] = Field(default_factory=list, max_length=len(CATEGORIES))


def _open_trip(trip: Trip) -> None:
    if trip.status in LOCKED:
        raise conflict("This trip no longer accepts changes")


# ---------------------------------------------------------------- trip assumptions (journey stage 1)

@router.get("/trips/{trip_id}/assumptions")
def assumptions(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    trip, me = require_trip_permission(db, user.id, trip_id, P.ITINERARY_VIEW)
    people = [(p, u) for p, u in active_people(db, trip_id) if can(p, P.TRIP_RSVP) and p.role != "guest"]
    planner = can(me, P.ITINERARY_MANAGE)
    open_decisions = db.scalar(select(func.count()).select_from(Decision).where(
        Decision.trip_id == trip_id, Decision.status.in_(("draft", "open", "closed")))) or 0
    missing = [label for label, value in (
        ("Destination", trip.destination), ("Dates", trip.start_date and trip.end_date),
        ("Budget per golfer", trip.budget_per_person), ("Trip character", trip.trip_character)) if value in (None, "")]
    # Destination and dates are confirmed once the group decided them or the trip itself is confirmed.
    settled = trip.status in ("confirmed", "in_progress", "completed", "closed")
    decided = set(db.scalars(select(Decision.category).where(Decision.trip_id == trip_id, Decision.status == "finalized")))

    def state(value, confirmed=False):
        return "undecided" if value in (None, "") else "confirmed" if confirmed else "proposed"
    if open_decisions:
        missing.append(f"{open_decisions} decision(s) still open")
    without = sum(1 for p, _ in people if not p.origin)
    if without:
        missing.append(f"Starting point of {without} golfer(s)")
    return {
        "budget_per_person": None if trip.budget_per_person is None else str(trip.budget_per_person),
        "trip_character": trip.trip_character, "destination": trip.destination,
        "start_date": trip.start_date, "end_date": trip.end_date, "my_origin": me.origin,
        "proposed_origins": trip.proposed_origins, "currency": trip.currency,
        "states": {
            "destination": state(trip.destination, settled or bool(decided & {"destination", "package"})),
            "dates": state(trip.start_date and trip.end_date, settled),
            "budget": state(trip.budget_per_person), "character": state(trip.trip_character),
            "origins": state(trip.proposed_origins),
        },
        # Who travels from where is travel data: names only for planners.
        "origins": [{"origin": o, "count": n} for o, n in sorted(Counter(p.origin for p, _ in people if p.origin).items())] if planner else None,
        "golfer_origins": [{"name": display_name(u), "origin": p.origin} for p, u in people] if planner else None,
        "missing": missing, "can_edit": can(me, P.TRIP_UPDATE) and trip.status not in LOCKED,
    }


@router.put("/trips/{trip_id}/assumptions")
def set_assumptions(trip_id: UUID, data: AssumptionsIn, db: DB, user: CurrentUser) -> dict:
    trip, _ = require_trip_permission(db, user.id, trip_id, P.TRIP_UPDATE, for_update=True)
    _open_trip(trip)
    trip.budget_per_person, trip.trip_character = data.budget_per_person, data.trip_character or None
    if "proposed_origins" in data.model_fields_set:
        trip.proposed_origins = data.proposed_origins or None
    audit.record(db, user.id, "trip.assumptions_saved", "trip", trip_id, trip_id=trip_id,
                 data={"budget_per_person": data.budget_per_person})
    db.commit()
    return assumptions(trip_id, db, user)


@router.put("/trips/{trip_id}/origin/me")
def set_origin(trip_id: UUID, data: OriginIn, db: DB, user: CurrentUser) -> dict:
    trip, me = require_trip_permission(db, user.id, trip_id, P.ITINERARY_VIEW)
    _open_trip(trip)
    me.origin = data.origin or None
    # Where someone travels from is private, so the entry only says that it changed.
    audit.record(db, user.id, "origin.updated", "participant", me.id, trip_id=trip_id)
    db.commit()
    return assumptions(trip_id, db, user)


# ---------------------------------------------------------------- documents

@router.get("/trips/{trip_id}/documents")
def documents(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    require_trip_permission(db, user.id, trip_id, P.ITINERARY_VIEW)
    rows = db.scalars(select(TripDocument).where(TripDocument.trip_id == trip_id).order_by(TripDocument.created_at))
    return [{"id": d.id, "title": d.title, "url": d.url, "note": d.note} for d in rows]


@router.post("/trips/{trip_id}/documents", status_code=201)
def add_document(trip_id: UUID, data: DocumentIn, db: DB, user: CurrentUser) -> dict:
    trip, _ = require_trip_permission(db, user.id, trip_id, P.ITINERARY_MANAGE)
    _open_trip(trip)
    lock_trip(db, trip_id)
    if db.scalar(select(TripDocument.id).where(TripDocument.trip_id == trip_id, TripDocument.url == str(data.url)).limit(1)):
        raise conflict("This link is already listed")
    row = TripDocument(trip_id=trip_id, title=data.title, url=str(data.url), note=data.note, added_by=user.id)
    db.add(row)
    db.flush()
    audit.record(db, user.id, "document.added", "document", row.id, trip_id=trip_id)
    db.commit()
    return {"id": row.id}


@router.delete("/trips/{trip_id}/documents/{document_id}", status_code=204)
def remove_document(trip_id: UUID, document_id: UUID, db: DB, user: CurrentUser) -> None:
    require_trip_permission(db, user.id, trip_id, P.ITINERARY_MANAGE)
    row = db.get(TripDocument, document_id)
    if row is None or row.trip_id != trip_id:
        raise denied()
    db.delete(row)
    audit.record(db, user.id, "document.removed", "document", document_id, trip_id=trip_id)
    db.commit()


# ---------------------------------------------------------------- group history and reuse

@router.get("/groups/{group_id}/history")
def group_history(group_id: UUID, db: DB, user: CurrentUser) -> dict:
    """Which trips the group has made and who keeps coming back. No money, votes or travel."""
    membership = require_group_permission(db=db, user_id=user.id, group_id=group_id, permission=P.GROUP_VIEW)
    group = db.get(Group, group_id)
    trips = db.scalars(select(Trip).where(Trip.group_id == group_id, Trip.is_active.is_(True),
                                          Trip.status != "cancelled").order_by(Trip.start_date.desc().nulls_first())).all()
    seats = Counter()
    listed = []
    for trip in trips:
        golfers = [(p, u) for p, u in active_people(db, trip.id) if p.rsvp_status == "confirmed"]
        seats.update({display_name(u) for _, u in golfers})
        listed.append({"id": trip.id, "name": trip.name, "status": trip.status, "start_date": trip.start_date,
                       "destination": trip.destination, "golfers": len(golfers),
                       "started_from_previous": trip.copied_from_trip_id is not None})
    returning = sorted(name for name, n in seats.items() if n > 1)
    return {"trips": listed, "house_rules": group.house_rules or "",
            "can_edit": membership.role in ("organizer", "co_organizer"),
            "measures": {"trips": len(listed), "started_from_previous": sum(t["started_from_previous"] for t in listed),
                         "golfers": len(seats), "returning_golfers": len(returning)},
            "returning": returning}


@router.put("/groups/{group_id}/house-rules")
def set_house_rules(group_id: UUID, data: RulesIn, db: DB, user: CurrentUser) -> dict:
    membership = require_group_permission(db=db, user_id=user.id, group_id=group_id, permission=P.GROUP_VIEW)
    if membership.role not in ("organizer", "co_organizer"):
        raise denied()
    group = db.get(Group, group_id)
    if group.house_rules != (data.house_rules or None):  # saving the same text again changes nothing
        group.house_rules = data.house_rules or None
        audit.record(db, user.id, "group.house_rules_saved", "group", group_id, group_id=group_id)
        db.commit()
    return group_history(group_id, db, user)


# ---------------------------------------------------------------- settings

@router.get("/settings")
def read_settings(db: DB, user: CurrentUser) -> dict:
    saved = db.get(NotificationPreference, user.id)
    mine = db.execute(select(Trip.name, TripParticipant.role).join(TripParticipant, TripParticipant.trip_id == Trip.id)
                      .where(TripParticipant.user_id == user.id, TripParticipant.is_active.is_(True), Trip.is_active.is_(True))
                      .order_by(Trip.name)).all()
    return {
        "notifications": {"email": saved.email if saved else True, "muted": saved.muted if saved else [],
                          "categories": list(CATEGORIES)},
        "roles": [{"trip": name, "role": role} for name, role in mine],
        "plan": {"name": "Proof of concept", "billing_enabled": False,
                 "note": "There is nothing to pay. GolfTrip Connect does not charge, hold or move money in this version."},
        "integrations": [
            {"name": "Email", "state": "Mock: written to local files, nothing is sent"},
            {"name": "Golf Packages", "state": "Mock integration: sample data, no live supplier, not bookable"},
            {"name": "Recap assistant", "state": f"Local model {settings.OLLAMA_MODEL}; a plain template is used if unavailable"},
            {"name": "Payments", "state": "None. Payments are made elsewhere and recorded"},
        ],
        "operations": user.platform_role == "operations",
    }


@router.put("/settings/notifications")
def save_notifications(data: NotificationIn, db: DB, user: CurrentUser) -> dict:
    row = db.get(NotificationPreference, user.id) or NotificationPreference(user_id=user.id)
    row.email, row.muted = data.email, sorted(set(data.muted) & set(CATEGORIES))
    db.add(row)
    audit.record(db, user.id, "settings.notifications_saved", "user", user.id, data={"email": row.email, "muted": row.muted})
    db.commit()
    return read_settings(db, user)


@router.get("/game-definitions")
def game_definitions(db: DB, user: CurrentUser) -> list[dict]:
    rows = db.scalars(select(GameDefinitionVersion).order_by(GameDefinitionVersion.type, GameDefinitionVersion.version))
    return [{"type": d.type, "version": d.version, "name": d.name, "rules": d.rules, "common": d.common} for d in rows]
