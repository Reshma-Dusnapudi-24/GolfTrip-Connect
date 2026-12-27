from collections.abc import Iterable
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.modules.notifications.models import OutboxEvent


def publish(db: Session, topic: str, payload: dict, dedupe_key: str | None = None) -> bool:
    """Queue an event in the caller's transaction. Returns False if already queued."""
    statement = insert(OutboxEvent).values(topic=topic, payload=payload, dedupe_key=dedupe_key)
    result = db.execute(
        statement.on_conflict_do_nothing(index_elements=["dedupe_key"]).returning(OutboxEvent.id)
    )
    return result.first() is not None


def notify(
    db: Session, user_ids: Iterable[UUID], kind: str, title: str, body: str,
    *, trip_id: UUID | None = None, link: str | None = None, dedupe: str | None = None,
) -> int:
    """Targeted notification: one event per recipient, never a broadcast."""
    return sum(
        publish(db, "notification", {
            "user_id": str(user_id), "trip_id": str(trip_id) if trip_id else None,
            "kind": kind, "title": title, "body": body, "link": link,
        }, f"{dedupe}:{user_id}" if dedupe else None)
        for user_id in dict.fromkeys(user_ids)
    )
