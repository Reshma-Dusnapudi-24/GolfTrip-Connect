"""Support views and actions. Counts and states only: never names, notes, travel or amounts."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import Field
from sqlalchemy import func, select

from app.core.validation import Worded
from app.core.api import DB, CurrentUser, RequestModel, conflict, denied
from app.core.observability import ALERTS, alert, recorded_alerts
from app.modules.audit import service as audit
from app.modules.audit.models import AuditEvent
from app.modules.authorization.permissions import Permission as P
from app.modules.finance.models import PaymentRecord, ResolutionTask
from app.modules.golf.models import GolfRound, ScoreConflict, ScoreEvent
from app.modules.identity.models import User
from app.modules.notifications.models import OutboxEvent
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import Trip, TripParticipant
from app.modules.trips.people import display_name
from app.workers.runner import MAX_ATTEMPTS

router = APIRouter(tags=["Operations"])


def operator(user: CurrentUser) -> User:
    if user.platform_role != "operations":
        alert("authorization_anomaly", area="operations", user_id=str(user.id))
        raise denied()
    return user


Operator = Annotated[User, Depends(operator)]


def _count(db, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


@router.get("/operations/health")
def health(db: DB, user: Operator) -> dict:
    waiting = OutboxEvent.processed_at.is_(None)
    return {"notifications_waiting": _count(db, OutboxEvent, waiting, OutboxEvent.attempts < MAX_ATTEMPTS),
            "notifications_failed": _count(db, OutboxEvent, waiting, OutboxEvent.attempts >= MAX_ATTEMPTS),
            "oldest_waiting": db.scalar(select(func.min(OutboxEvent.created_at)).where(waiting)),
            "open_score_conflicts": _count(db, ScoreConflict, ScoreConflict.resolved_at.is_(None)),
            "open_payment_disputes": _count(db, ResolutionTask, ResolutionTask.outcome.is_(None)),
            "trips": dict(db.execute(select(Trip.status, func.count()).group_by(Trip.status)).all()),
            "alerts_since_start": dict(ALERTS),
            "alerts_last_24_hours": recorded_alerts()}


@router.get("/operations/notifications/failed")
def failed_notifications(db: DB, user: Operator) -> list[dict]:
    """Delivery metadata only: never the recipient or the message."""
    rows = db.scalars(select(OutboxEvent).where(OutboxEvent.processed_at.is_(None), OutboxEvent.attempts >= MAX_ATTEMPTS)
                      .order_by(OutboxEvent.created_at).limit(100))
    return [{"id": e.id, "topic": e.topic, "attempts": e.attempts, "error": e.last_error, "queued_at": e.created_at} for e in rows]


class SupportAction(RequestModel):
    reason: Worded = Field(min_length=10, max_length=500)


@router.post("/operations/notifications/{event_id}:retry", status_code=204)
def retry_notification(event_id: UUID, data: SupportAction, db: DB, user: Operator) -> None:
    """The one change support can make: queue a failed delivery again. It cannot edit what is sent."""
    event = db.get(OutboxEvent, event_id, with_for_update=True)
    if event is None or event.processed_at is not None or event.attempts < MAX_ATTEMPTS:
        raise conflict("Only a failed delivery can be retried")
    event.attempts, event.last_error = 0, None
    audit.record(db, user.id, "support.notification_retried", "outbox_event", event_id, reason=data.reason)
    db.commit()


@router.get("/operations/actions")
def support_actions(db: DB, user: Operator) -> list[dict]:
    rows = db.scalars(select(AuditEvent).where(AuditEvent.action.like("support.%")).order_by(AuditEvent.id.desc()).limit(50))
    return [{"id": e.id, "action": e.action, "object": e.object_id, "reason": e.reason, "at": e.created_at} for e in rows]


@router.get("/operations/trips/{trip_id}/diagnostics")
def diagnostics(trip_id: UUID, db: DB, user: Operator, reason: Annotated[str, Query(min_length=10, max_length=500, pattern=r"^[^\x00]*$")]) -> dict:
    """Needs a stated reason, and the trip's organizers can see that support looked."""
    trip = db.get(Trip, trip_id)
    if trip is None:
        raise denied()
    audit.record(db, user.id, "support.viewed", "trip", trip_id, trip_id=trip_id, reason=reason)
    rounds = select(GolfRound.id).where(GolfRound.trip_id == trip_id)
    body = {"status": trip.status, "participants": _count(db, TripParticipant, TripParticipant.trip_id == trip_id),
            "rounds": _count(db, GolfRound, GolfRound.trip_id == trip_id),
            "score_events": _count(db, ScoreEvent, ScoreEvent.round_id.in_(rounds)),
            "open_score_conflicts": _count(db, ScoreConflict, ScoreConflict.round_id.in_(rounds), ScoreConflict.resolved_at.is_(None)),
            "payments_waiting": _count(db, PaymentRecord, PaymentRecord.trip_id == trip_id, PaymentRecord.status == "submitted"),
            "audit": audit.verify_chain(db, f"trip:{trip_id}")}
    db.commit()
    return body


@router.get("/trips/{trip_id}/audit")
def trip_audit(trip_id: UUID, db: DB, user: CurrentUser, before: int | None = None,
               limit: Annotated[int, Query(ge=1, le=200)] = 50) -> dict:
    require_trip_permission(db, user.id, trip_id, P.AUDIT_VIEW)
    # Include people who have since left, so history never loses who did what.
    seats = db.execute(select(TripParticipant.id, User).join(User, User.id == TripParticipant.user_id)
                       .where(TripParticipant.trip_id == trip_id)).all()
    people = {str(participant_id): display_name(user) for participant_id, user in seats}
    names = {user.id: display_name(user) for _, user in seats}
    query = select(AuditEvent).where(AuditEvent.scope == f"trip:{trip_id}").order_by(AuditEvent.id.desc()).limit(limit)
    events = db.scalars(query.where(AuditEvent.id < before) if before else query)
    return {"verified": audit.verify_chain(db, f"trip:{trip_id}")["valid"], "events": [
        {"id": e.id, "action": e.action, "reason": e.reason, "at": e.created_at,
         # Only roster changes add who was changed and from what; other event data is never returned.
         **({"subject": people.get(e.object_id), "change": {k: e.data[k] for k in ("from", "to", "role") if k in e.data}}
            if e.object_type == "participant" else {}),
         "by": names.get(e.actor_id) or ("GolfTrip Connect support" if e.action.startswith("support.") else "System")} for e in events]}
