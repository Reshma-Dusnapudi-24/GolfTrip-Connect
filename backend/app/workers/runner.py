"""Background worker: delivers outbox events and runs scheduled jobs.

    python -m app.workers [--once]
"""

import sys
import time
from collections.abc import Callable
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.database.models  # noqa: F401  (registers every table)
from app.core.api import utc_now
from app.core.observability import alert, configure_logging, logger
from app.database.session import SessionLocal
from app.modules.identity.models import User
from app.modules.notifications import email
from app.modules.notifications.models import Notification, OutboxEvent
from app.modules.workspace.models import NotificationPreference

MAX_ATTEMPTS = 5
SCHEDULED: list[Callable[[Session], None]] = []


def deliver_notification(db: Session, payload: dict) -> None:
    user = db.get(User, UUID(payload["user_id"]))
    if user is None or not user.is_active:
        return
    db.add(Notification(
        user_id=user.id, trip_id=UUID(payload["trip_id"]) if payload["trip_id"] else None,
        kind=payload["kind"], title=payload["title"], body=payload["body"], link=payload["link"],
    ))
    if wants_email(db, user.id, payload["kind"]):
        email.send(user.email, payload["title"], payload["body"])


def category(kind: str) -> str:
    """Maps a notice to the groups golfers can switch off."""
    for prefix, name in (("decision", "decisions"), ("constraint", "decisions"), ("payment", "payments"),
                         ("itinerary", "itinerary"), ("golf", "golf"), ("invitation", "invitations")):
        if kind.startswith(prefix):
            return name
    return "reminders"


def wants_email(db: Session, user_id: UUID, kind: str) -> bool:
    saved = db.get(NotificationPreference, user_id)
    return saved is None or (saved.email and category(kind) not in saved.muted)


HANDLERS: dict[str, Callable[[Session, dict], None]] = {
    "notification": deliver_notification,
    "email": lambda db, p: email.send(p["to"], p["subject"], p["body"]),
}


def process_outbox(db: Session, limit: int = 100) -> int:
    pending = db.scalars(
        select(OutboxEvent).where(OutboxEvent.processed_at.is_(None), OutboxEvent.attempts < MAX_ATTEMPTS)
        .order_by(OutboxEvent.created_at).limit(limit).with_for_update(skip_locked=True)
    ).all()
    for event in pending:
        try:
            with db.begin_nested():
                handler = HANDLERS.get(event.topic)
                if handler:
                    handler(db, event.payload)
            event.processed_at = utc_now()
        except Exception as exc:  # keep the queue moving; retried up to MAX_ATTEMPTS
            event.attempts += 1
            event.last_error = type(exc).__name__
            alert("notification_failure", event_id=event.id, topic=event.topic, attempts=event.attempts)
    db.commit()
    return len(pending)


def run_scheduled(db: Session) -> None:
    for job in SCHEDULED:
        try:
            job(db)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("scheduled job failed", extra={"fields": {"job": job.__name__}})
            alert("scheduled_job_failure", job=job.__name__)


def tick(scheduled: bool = True) -> int:
    with SessionLocal() as db:
        if scheduled:
            run_scheduled(db)
        handled = process_outbox(db)
        backlog = db.scalar(select(func.count()).select_from(OutboxEvent).where(
            OutboxEvent.processed_at.is_(None))) or 0
        if backlog > 500:
            alert("sync_backlog", pending=backlog)
        return handled


def main() -> None:
    configure_logging()
    from app.workers import jobs  # noqa: F401  (registers scheduled jobs)

    if "--once" in sys.argv:
        tick()
        return
    logger.info("worker started")
    count = 0
    while True:
        try:
            tick(scheduled=count % 30 == 0)
        except Exception:
            logger.exception("worker tick failed")
        count += 1
        time.sleep(2)

