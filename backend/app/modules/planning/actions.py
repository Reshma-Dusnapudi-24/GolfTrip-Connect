"""What each golfer still has to do. People who are done are never listed or reminded (PLN-002)."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.api import conflict, utc_now
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.decisions.models import Decision, VoteResponse
from app.modules.finance.ledger import load_facts, today
from app.modules.finance.models import ParticipantObligation
from app.modules.golf.models import HandicapSnapshot
from app.modules.notifications.service import notify
from app.modules.planning.models import ParticipantTravel, ResourceAssignment, TripResource
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import Trip
from app.modules.trips.people import active_people, can, display_name


def outstanding(db: Session, trip: Trip, only_user: UUID | None = None) -> dict[UUID, list[dict]]:
    base = f"/trips/{trip.id}"
    people = [(p, u) for p, u in active_people(db, trip.id) if only_user in (None, u.id)]
    todo: dict[UUID, list[dict]] = {p.id: [] for p, _ in people}
    if trip.status in ("closed", "cancelled"):
        return todo
    planning = trip.status != "completed"

    def add(pid, kind, title, link, due=None, urgent=False):
        todo[pid].append({"kind": kind, "title": title, "link": base + link, "due": due, "urgent": urgent})

    decisions = db.scalars(select(Decision).where(Decision.trip_id == trip.id, Decision.status == "open",
                                                  Decision.deadline > utc_now()).order_by(Decision.deadline)).all()
    votes = {(v.decision_id, v.voter_id): v for v in db.scalars(select(VoteResponse).where(
        VoteResponse.decision_id.in_([d.id for d in decisions]), VoteResponse.is_current.is_(True)))}
    travel = {t.participant_id: t for t in db.scalars(select(ParticipantTravel).where(
        ParticipantTravel.participant_id.in_(todo)))}
    has_rooms = db.scalar(select(TripResource.id).where(
        TripResource.trip_id == trip.id, TripResource.kind == "room", TripResource.active.is_(True)).limit(1))
    roomed = set(db.scalars(select(ResourceAssignment.participant_id).join(
        TripResource, TripResource.id == ResourceAssignment.resource_id).where(
        TripResource.trip_id == trip.id, TripResource.kind == "room", TripResource.active.is_(True))))

    rated = set(db.scalars(select(HandicapSnapshot.participant_id).where(HandicapSnapshot.participant_id.in_(todo))))

    for p, u in people:
        if trip.status in ("draft", "planning") and can(p, P.TRIP_RSVP) and p.rsvp_status in ("invited", "viewed", "interested"):
            add(p.id, "rsvp", "Say whether you are coming", "", urgent=True)
        if planning and can(p, P.DECISION_VOTE) and p.rsvp_status != "declined":
            for d in decisions:
                vote = votes.get((d.id, u.id))
                if vote is None or vote.options_version < d.review_version:
                    add(p.id, "vote", f"{'Vote on' if vote is None else 'Review your vote on'} {d.title}",
                        f"/decide/{d.id}", d.deadline, (d.deadline - utc_now()).days < 2)
        if planning and can(p, P.ITINERARY_VIEW) and p.rsvp_status == "confirmed":
            t = travel.get(p.id)
            if t is None or not (t.arrival and t.departure):
                add(p.id, "travel", "Add your arrival and departure", "/plan")
            if has_rooms and p.id not in roomed and not (t and t.room_request):
                add(p.id, "room", "You have no room yet: add a room request", "/plan")
            if p.id not in rated:
                add(p.id, "handicap", "Add your handicap", "/play")
    for f in load_facts(db, ParticipantObligation.participant_id.in_(todo)):
        left = f.balance - f.pending
        if left > 0 and not f.disputed and f.commitment.status != "estimated":
            add(f.obligation.participant_id, "payment",
                f"Pay ${left:,.2f} for {f.commitment.description} ({f.obligation.component})", "/money", f.due_date,
                bool(f.due_date and (f.due_date - today()).days <= 14))
    return todo


def my_actions(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    trip, me = require_trip_permission(db, user_id, trip_id, P.TRIP_VIEW)
    return outstanding(db, trip, user_id)[me.id]


def group_actions(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    """The organizer's chase list. Payment items need finance access, so co-organizers do not see them."""
    trip, me = require_trip_permission(db, user_id, trip_id, P.TRIP_MANAGE_PARTICIPANTS)
    todo, money = outstanding(db, trip), can(me, P.FINANCE_VIEW_ALL)
    rows = [{"participant_id": p.id, "name": display_name(u),
             "actions": [a for a in todo[p.id] if money or a["kind"] != "payment"]}
            for p, u in active_people(db, trip_id)]
    return [r for r in rows if r["actions"]]


def remind(db: Session, trip_id: UUID, kind: str, participant_ids: list[UUID], user_id: UUID) -> int:
    trip, _ = require_trip_permission(db, user_id, trip_id, P.NOTIFICATION_SEND)
    todo, users, sent = outstanding(db, trip), {p.id: u.id for p, u in active_people(db, trip_id)}, 0
    for pid in dict.fromkeys(participant_ids):
        items = [a for a in todo.get(pid, []) if a["kind"] == kind]
        if not items:
            raise conflict("Someone in that list has already done this. Refresh the list.")
        sent += notify(db, [users[pid]], kind, f"{trip.name}: {items[0]['title']}", "; ".join(a["title"] for a in items),
                       trip_id=trip_id, link=items[0]["link"], dedupe=f"remind-{kind}:{trip_id}:{today()}")
    audit.record(db, user_id, f"{kind}.reminded", "trip", trip_id, trip_id=trip_id,
                 data={"participants": participant_ids, "sent": sent})
    db.commit()
    return sent
