from datetime import timezone
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.api import conflict, denied, invalid
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.authorization.role_permissions import get_role_permissions
from app.modules.authorization.enums import Role
from app.modules.notifications.service import notify
from app.modules.planning.models import (
    ItineraryChange, ItineraryItem, ParticipantTravel, ResourceAssignment, TripResource,
)
from app.modules.planning.schemas import AssignmentsIn, ItemIn, ItemUpdate, ResourceIn, TravelIn, is_room_number
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import Trip, TripParticipant, TripRSVPHistory
from app.modules.trips.people import active_people, can, display_name, lock_trip, names_by_participant, same_text

LOCKED = {"completed", "closed", "cancelled"}


def _plan(db: Session, trip_id: UUID, user_id: UUID, permission: P) -> tuple[Trip, TripParticipant]:
    trip, me = require_trip_permission(db, user_id, trip_id, permission)
    if trip.status in LOCKED:
        raise conflict("This trip no longer accepts changes")
    return trip, me


def _members(db: Session, trip_id: UUID, ids: list[UUID]) -> dict[UUID, TripParticipant]:
    """Travelling participants only: guests and spectators never appear in the plan."""
    people = {p.id: p for p, _ in active_people(db, trip_id) if can(p, P.ITINERARY_VIEW)}
    if set(ids) - set(people) or len(set(ids)) != len(ids):
        raise invalid("Choose golfers who are on this trip, once each")
    return people


# ---------------------------------------------------------------- roster and access

def access(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    """What the signed-in person may do here. The interface uses it; the API still checks every call."""
    trip, me = require_trip_permission(db, user_id, trip_id, P.SCORE_VIEW)
    # PLN-001 "viewed": an invited golfer who opens the trip has seen the invitation.
    if me.rsvp_status == "invited" and trip.status in ("draft", "planning") and can(me, P.TRIP_RSVP):
        me.rsvp_status = "viewed"
        db.add(TripRSVPHistory(participant_id=me.id, previous_status="invited", new_status="viewed",
                                          changed_by=user_id, reason="Opened the trip"))
        db.commit()
    return {"trip_id": trip.id, "trip_name": trip.name, "status": trip.status, "participant_id": me.id,
            "role": me.role, "rsvp_status": me.rsvp_status,
            "permissions": sorted(p.value for p in get_role_permissions(Role(me.role)))}


def spectating(db: Session, user_id: UUID) -> list[dict]:
    """Leaderboards this person was invited to watch. Name only: spectators never see trip details (BR-14)."""
    rows = db.execute(select(Trip.id, Trip.name).join(TripParticipant).where(
        TripParticipant.user_id == user_id, TripParticipant.role == Role.SPECTATOR, TripParticipant.is_active, Trip.is_active)
        .order_by(Trip.name))
    return [{"trip_id": i, "trip_name": name} for i, name in rows]


def roster(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    _, me = require_trip_permission(db, user_id, trip_id, P.TRIP_VIEW)
    # Addresses go to the people who run the roster; everyone else sees only their own.
    manager = can(me, P.TRIP_MANAGE_PARTICIPANTS)
    return [{"participant_id": p.id, "user_id": u.id, "name": display_name(u), "role": p.role,
             "rsvp_status": p.rsvp_status, "is_me": u.id == user_id,
             **({"email": u.email} if manager or u.id == user_id else {})} for p, u in active_people(db, trip_id)]


# ---------------------------------------------------------------- itinerary

def _audience(db: Session, trip_id: UUID, participant_ids: list[str]) -> set[UUID]:
    return {p.user_id for p, _ in active_people(db, trip_id) if can(p, P.ITINERARY_VIEW)
            and p.rsvp_status != "declined" and (not participant_ids or str(p.id) in participant_ids)}


def _present_item(item: ItineraryItem) -> dict:
    zone = ZoneInfo(item.time_zone)
    return {
        "id": item.id, "kind": item.kind, "title": item.title, "location": item.location,
        "starts_at": item.starts_at, "ends_at": item.ends_at, "time_zone": item.time_zone,
        "local_start": item.starts_at.astimezone(zone).replace(tzinfo=None).isoformat(timespec="minutes"),
        "local_end": item.ends_at.astimezone(zone).replace(tzinfo=None).isoformat(timespec="minutes") if item.ends_at else None,
        "notes": item.notes, "participant_ids": item.participant_ids, "version": item.version,
        "cancelled": item.cancelled,
    }


def list_items(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    _, me = require_trip_permission(db, user_id, trip_id, P.ITINERARY_VIEW)
    items = db.scalars(select(ItineraryItem).where(ItineraryItem.trip_id == trip_id)
                       .order_by(ItineraryItem.starts_at, ItineraryItem.id))
    return [_present_item(i) for i in items
            if can(me, P.ITINERARY_MANAGE) or not i.participant_ids or str(me.id) in i.participant_ids]


def release_assignments(db: Session, trip: Trip, participant: TripParticipant, actor_id: UUID) -> None:
    """Someone who is not coming holds no bed or seat. Costs change only when a new split is approved."""
    held = db.scalars(select(ResourceAssignment).where(ResourceAssignment.participant_id == participant.id)).all()
    if not held:
        return
    for row in held:
        resource = db.get(TripResource, row.resource_id)
        audit.record(db, actor_id, f"{resource.kind}.released", resource.kind, resource.id, trip_id=trip.id,
                     data={"participant_id": participant.id})
        db.delete(row)
    planners = [p.user_id for p, _ in active_people(db, trip.id) if can(p, P.ROOM_ASSIGNMENT_MANAGE) and p.user_id != actor_id]
    notify(db, planners, "itinerary", "A room or ride place is free again",
           "Someone is no longer coming. Check rooms and rides.", trip_id=trip.id, link=f"/trips/{trip.id}/plan")


def _values(data: ItemIn) -> dict:
    values = data.model_dump(exclude={"version"})
    for key in ("starts_at", "ends_at"):
        values[key] = values[key] and values[key].astimezone(timezone.utc)
    return values | {"participant_ids": [str(p) for p in data.participant_ids]}


def _when(item: ItineraryItem) -> str:
    return item.starts_at.astimezone(ZoneInfo(item.time_zone)).strftime("%a %d %b, %H:%M") + f" ({item.time_zone})"


def create_item(db: Session, trip_id: UUID, data: ItemIn, user_id: UUID) -> dict:
    _plan(db, trip_id, user_id, P.ITINERARY_MANAGE)
    _members(db, trip_id, data.participant_ids)
    values = _values(data)
    lock_trip(db, trip_id)
    for other in db.scalars(select(ItineraryItem).where(
            ItineraryItem.trip_id == trip_id, ItineraryItem.kind == data.kind, same_text(ItineraryItem.title, data.title),
            ItineraryItem.starts_at == values["starts_at"], ItineraryItem.cancelled.is_(False))):
        if set(other.participant_ids) == set(values["participant_ids"]):
            raise conflict("This is already on the plan at that time")
    item = ItineraryItem(trip_id=trip_id, **values)
    db.add(item)
    db.flush()
    db.add(ItineraryChange(item_id=item.id, version=1, actor_id=user_id, changes={"created": True}))
    audit.record(db, user_id, "itinerary.created", "itinerary_item", item.id, trip_id=trip_id)
    notify(db, _audience(db, trip_id, item.participant_ids) - {user_id}, "itinerary", f"Added to the plan: {item.title}",
           _when(item), trip_id=trip_id, link=f"/trips/{trip_id}/plan")
    db.commit()
    return _present_item(item)


def _item(db: Session, item_id: UUID, user_id: UUID) -> ItineraryItem:
    item = db.get(ItineraryItem, item_id)
    if item is None:
        raise denied()
    _plan(db, item.trip_id, user_id, P.ITINERARY_MANAGE)
    item = db.scalar(select(ItineraryItem).where(ItineraryItem.id == item_id).with_for_update()
                     .execution_options(populate_existing=True))
    if item.cancelled:
        raise conflict("This item was cancelled")
    return item


def _saved(db: Session, item: ItineraryItem, changes: dict, before: list[str], title: str, user_id: UUID,
           reason: str | None = None) -> None:
    item.version += 1
    db.add(ItineraryChange(item_id=item.id, version=item.version, actor_id=user_id, changes=changes))
    audit.record(db, user_id, "itinerary.changed", "itinerary_item", item.id, trip_id=item.trip_id, reason=reason,
                 data={"fields": sorted(changes)})
    # People removed from an item are affected too, so both audiences hear about it.
    people = _audience(db, item.trip_id, before) | _audience(db, item.trip_id, item.participant_ids)
    notify(db, people - {user_id}, "itinerary", title, _when(item) + (f". {reason}" if reason else ""),
           trip_id=item.trip_id, link=f"/trips/{item.trip_id}/plan")
    db.commit()


def update_item(db: Session, item_id: UUID, data: ItemUpdate, user_id: UUID) -> dict:
    item = _item(db, item_id, user_id)
    if item.version != data.version:
        raise conflict("Someone else changed this item. Reload it and try again.")
    _members(db, item.trip_id, data.participant_ids)
    before, changes = item.participant_ids, {}
    for key, new in _values(data).items():
        old = getattr(item, key)
        if old != new:
            changes[key] = {"from": str(old) if old is not None else None, "to": str(new) if new is not None else None}
            setattr(item, key, new)
    if changes:
        _saved(db, item, changes, before, f"Plan changed: {item.title}", user_id)
    return _present_item(item)


def cancel_item(db: Session, item_id: UUID, reason: str, user_id: UUID) -> None:
    item = _item(db, item_id, user_id)
    item.cancelled = True
    _saved(db, item, {"cancelled": {"from": "False", "to": "True"}}, item.participant_ids,
           f"Cancelled: {item.title}", user_id, reason)


def item_history(db: Session, item_id: UUID, user_id: UUID) -> list[dict]:
    item = db.get(ItineraryItem, item_id)
    if item is None:
        raise denied()
    _, me = require_trip_permission(db, user_id, item.trip_id, P.ITINERARY_VIEW)
    if item.participant_ids and str(me.id) not in item.participant_ids and not can(me, P.ITINERARY_MANAGE):
        raise denied()
    who = {u.id: display_name(u) for _, u in active_people(db, item.trip_id)}
    rows = db.scalars(select(ItineraryChange).where(ItineraryChange.item_id == item_id).order_by(ItineraryChange.version))
    return [{"version": r.version, "changes": r.changes, "by": who.get(r.actor_id, "Former member"),
             "at": r.created_at} for r in rows]


# ---------------------------------------------------------------- rooms and rides

def _permission(kind: str) -> P:
    return P.ROOM_ASSIGNMENT_MANAGE if kind == "room" else P.RIDE_ASSIGNMENT_MANAGE


def _assigned(db: Session, trip_id: UUID, kind: str | None = None) -> list[tuple[TripResource, ResourceAssignment]]:
    query = select(TripResource, ResourceAssignment).join(
        ResourceAssignment, ResourceAssignment.resource_id == TripResource.id).where(
        TripResource.trip_id == trip_id, TripResource.active.is_(True))
    if kind:
        query = query.where(TripResource.kind == kind)
    return [(r, a) for r, a in db.execute(query.order_by(TripResource.name, ResourceAssignment.id))]


def list_resources(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    """Planners see every occupant; golfers see occupancy counts plus who shares with them."""
    _, me = require_trip_permission(db, user_id, trip_id, P.ITINERARY_VIEW)
    names, people = names_by_participant(db, trip_id), {}
    for r, a in _assigned(db, trip_id):
        people.setdefault(r.id, []).append(a)
    out = []
    for r in db.scalars(select(TripResource).where(TripResource.trip_id == trip_id, TripResource.active.is_(True))
                        .order_by(TripResource.kind, TripResource.place, TripResource.name)):
        mine = any(a.participant_id == me.id for a in people.get(r.id, []))
        visible = mine or can(me, _permission(r.kind))
        out.append({"needs_correction": r.kind == "room" and can(me, _permission(r.kind)) and not is_room_number(r.name),
                    "id": r.id, "kind": r.kind, "place": r.place, "name": r.name, "room_type": r.room_type,
                    "beds": r.beds, "capacity": r.capacity, "departs_at": r.departs_at,
                    "occupied": len(people.get(r.id, [])), "mine": mine,
                    "people": [{"participant_id": a.participant_id, "name": names[a.participant_id], "nights": a.nights}
                               for a in sorted(people.get(r.id, []), key=lambda a: names[a.participant_id])]
                    if visible else None})
    return out


def create_resource(db: Session, trip_id: UUID, data: ResourceIn, user_id: UUID) -> UUID:
    _plan(db, trip_id, user_id, _permission(data.kind))
    lock_trip(db, trip_id)
    if db.scalar(select(TripResource.id).where(
            TripResource.trip_id == trip_id, TripResource.kind == data.kind, TripResource.active.is_(True),
            same_text(TripResource.place, data.place), same_text(TripResource.name, data.name),
            TripResource.departs_at.is_not_distinct_from(data.departs_at)).limit(1)):
        raise conflict(f"{data.name} at {data.place} is already listed")
    resource = TripResource(trip_id=trip_id, **data.model_dump())
    db.add(resource)
    db.flush()
    audit.record(db, user_id, f"{data.kind}.created", data.kind, resource.id, trip_id=trip_id)
    db.commit()
    return resource.id


def _resource(db: Session, resource_id: UUID, user_id: UUID) -> TripResource:
    resource = db.get(TripResource, resource_id)
    if resource is None or not resource.active:
        raise denied()
    _plan(db, resource.trip_id, user_id, _permission(resource.kind))
    # Lock every room and ride of the trip, in ID order, so parallel edits cannot double-book.
    db.scalars(select(TripResource.id).where(TripResource.trip_id == resource.trip_id)
               .order_by(TripResource.id).with_for_update()).all()
    return resource


def update_room(db: Session, resource_id: UUID, data: ResourceIn, user_id: UUID) -> None:
    """Corrects a room in place. Who sleeps there and what anyone owes are left as they are."""
    resource = _resource(db, resource_id, user_id)
    if resource.kind != "room" or data.kind != "room":
        raise invalid("Only rooms can be edited")
    lock_trip(db, resource.trip_id)
    if db.scalar(select(TripResource.id).where(
            TripResource.trip_id == resource.trip_id, TripResource.kind == "room", TripResource.active.is_(True),
            TripResource.id != resource.id, same_text(TripResource.place, data.place),
            same_text(TripResource.name, data.name)).limit(1)):
        raise conflict(f"{data.name} at {data.place} is already listed")
    inside = set(db.scalars(select(ResourceAssignment.participant_id).where(ResourceAssignment.resource_id == resource.id)))
    if data.capacity < len(inside):
        raise conflict(f"{len(inside)} golfers are in this room. Move some out before lowering how many it sleeps.")
    clash = {a.participant_id: r.name for r, a in _assigned(db, resource.trip_id, "room")
             if r.id != resource.id and r.place.strip().lower() == data.place.lower() and a.participant_id in inside}
    if clash:
        names = names_by_participant(db, resource.trip_id)
        raise conflict("; ".join(f"{names[p]} already has {room} at {data.place}" for p, room in clash.items()))
    before = {key: getattr(resource, key) for key in ("place", "name", "room_type", "beds", "capacity")}
    changes = {key: {"from": old, "to": getattr(data, key)} for key, old in before.items() if old != getattr(data, key)}
    if not changes:
        return
    for key in changes:
        setattr(resource, key, getattr(data, key))
    audit.record(db, user_id, "room.updated", "room", resource.id, trip_id=resource.trip_id, data=changes)
    user_of = {p.id: p.user_id for p, _ in active_people(db, resource.trip_id)}
    notify(db, {user_of[p] for p in inside if p in user_of} - {user_id}, "itinerary", "Your room details changed",
           f"{resource.name}, {resource.place}", trip_id=resource.trip_id, link=f"/trips/{resource.trip_id}/plan")
    db.commit()


def remove_resource(db: Session, resource_id: UUID, user_id: UUID) -> None:
    resource = _resource(db, resource_id, user_id)
    if db.scalar(select(ResourceAssignment.id).where(ResourceAssignment.resource_id == resource.id).limit(1)):
        raise conflict("Move everyone out first")
    resource.active = False
    audit.record(db, user_id, f"{resource.kind}.removed", resource.kind, resource.id, trip_id=resource.trip_id)
    db.commit()


def assign(db: Session, resource_id: UUID, data: AssignmentsIn, user_id: UUID) -> None:
    resource = _resource(db, resource_id, user_id)
    wanted = {a.participant_id: a.nights for a in data.assignments}
    people = _members(db, resource.trip_id, [a.participant_id for a in data.assignments])
    if len(wanted) > resource.capacity:
        raise conflict(f"{resource.name} only has space for {resource.capacity}")
    if any(people[p].rsvp_status == "declined" for p in wanted):
        raise conflict("Someone in that list has declined the trip")
    if resource.kind == "room":
        clash = {a.participant_id: r.name for r, a in _assigned(db, resource.trip_id, "room")
                 if r.id != resource.id and r.place.strip().lower() == resource.place.strip().lower() and a.participant_id in wanted}
        if clash:
            names = names_by_participant(db, resource.trip_id)
            raise conflict("; ".join(f"{names[p]} is already in {room}" for p, room in clash.items()))
    if resource.kind == "ride":
        if any(wanted.values()):
            raise invalid("Nights apply to rooms, not rides")
        if resource.departs_at:
            twice = {a.participant_id: r.name for r, a in _assigned(db, resource.trip_id, "ride")
                     if r.id != resource.id and r.departs_at == resource.departs_at and a.participant_id in wanted}
            if twice:
                names = names_by_participant(db, resource.trip_id)
                raise conflict("; ".join(f"{names[p]} is already in {ride}, which leaves at the same time" for p, ride in twice.items()))
    else:
        trip = db.get(Trip, resource.trip_id)
        if trip.start_date and trip.end_date:
            longest = max((trip.end_date - trip.start_date).days, 1)
            if any(nights and nights > longest for nights in wanted.values()):
                raise invalid(f"This trip has {longest} night(s)")
    current = {a.participant_id: a for a in db.scalars(
        select(ResourceAssignment).where(ResourceAssignment.resource_id == resource.id))}
    for pid, row in current.items():
        if pid not in wanted:
            db.delete(row)
    for pid, nights in wanted.items():
        if pid in current:
            current[pid].nights = nights
        else:
            db.add(ResourceAssignment(resource_id=resource.id, participant_id=pid, nights=nights))
    moved = set(wanted) ^ set(current)
    audit.record(db, user_id, f"{resource.kind}.assigned", resource.kind, resource.id, trip_id=resource.trip_id,
                 data={"participants": [str(p) for p in wanted]})
    user_of = {p.id: p.user_id for p, _ in active_people(db, resource.trip_id)}
    notify(db, {user_of[p] for p in moved if p in user_of} - {user_id}, "itinerary",
           f"Your {resource.kind} assignment changed", f"{resource.name}, {resource.place}",
           trip_id=resource.trip_id, link=f"/trips/{resource.trip_id}/plan")
    db.commit()


# ---------------------------------------------------------------- private travel

def _present_travel(row: ParticipantTravel | None) -> dict:
    return {k: getattr(row, k, None) for k in ("arrival", "departure", "room_request", "ride_request", "updated_at")}


def my_travel(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    _, me = require_trip_permission(db, user_id, trip_id, P.ITINERARY_VIEW)
    return _present_travel(db.get(ParticipantTravel, me.id))


def save_travel(db: Session, trip_id: UUID, data: TravelIn, user_id: UUID) -> dict:
    _, me = _plan(db, trip_id, user_id, P.ITINERARY_VIEW)
    if data.arrival and data.departure and data.departure.at <= data.arrival.at:
        raise invalid("Departure must be after arrival")
    row = db.get(ParticipantTravel, me.id) or ParticipantTravel(participant_id=me.id)
    for key, value in data.model_dump(mode="json").items():
        setattr(row, key, value)
    db.add(row)
    # Travel details are private, so the audit entry only says that they changed.
    audit.record(db, user_id, "travel.updated", "participant", me.id, trip_id=trip_id)
    db.commit()
    return _present_travel(row)


def all_travel(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    require_trip_permission(db, user_id, trip_id, P.ITINERARY_MANAGE)
    return [{"participant_id": p.id, "name": display_name(u), **_present_travel(db.get(ParticipantTravel, p.id))}
            for p, u in active_people(db, trip_id) if can(p, P.ITINERARY_VIEW) and p.rsvp_status != "declined"]


# ---------------------------------------------------------------- facts the cost allocator uses

def room_types(db: Session, trip_id: UUID) -> dict[str, str]:
    return {str(a.participant_id): r.room_type for r, a in _assigned(db, trip_id, "room")}


def nights_by_participant(db: Session, trip: Trip) -> dict[str, Decimal]:
    """Nights from room assignments; a blank means the whole trip."""
    whole = (trip.end_date - trip.start_date).days if trip.start_date and trip.end_date else None
    out: dict[str, Decimal] = {}
    for _, a in _assigned(db, trip.id, "room"):
        nights = a.nights or whole
        if nights:
            key = str(a.participant_id)
            out[key] = out.get(key, Decimal(0)) + nights
    return out


def rounds_by_participant(db: Session, trip_id: UUID, people: list[str]) -> dict[str, Decimal]:
    rounds = db.scalars(select(ItineraryItem).where(
        ItineraryItem.trip_id == trip_id, ItineraryItem.kind == "round", ItineraryItem.cancelled.is_(False))).all()
    return {p: Decimal(sum(1 for r in rounds if not r.participant_ids or p in r.participant_ids)) for p in people}
