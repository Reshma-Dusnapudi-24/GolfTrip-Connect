import hashlib
import json
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.api import utc_now
from app.modules.audit.models import AuditEvent

GENESIS = "0" * 64


def _digest(prev_hash: str, event: AuditEvent) -> str:
    body = json.dumps({
        "scope": event.scope, "actor": str(event.actor_id), "action": event.action,
        "type": event.object_type, "id": event.object_id, "reason": event.reason,
        "data": event.data, "at": event.created_at.timestamp(),
    }, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((prev_hash + body).encode()).hexdigest()


def record(
    db: Session, actor_id: UUID | None, action: str, object_type: str, object_id,
    *, trip_id: UUID | None = None, group_id: UUID | None = None,
    reason: str | None = None, data: dict | None = None,
) -> AuditEvent:
    """Append an event inside the caller's transaction. Never put private notes in data."""
    scope = f"trip:{trip_id}" if trip_id else f"group:{group_id}" if group_id else "platform"
    db.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(scope, 0))))
    prev = db.scalar(
        select(AuditEvent.hash).where(AuditEvent.scope == scope).order_by(AuditEvent.id.desc()).limit(1)
    ) or GENESIS
    event = AuditEvent(
        scope=scope, actor_id=actor_id, action=action, object_type=object_type,
        object_id=str(object_id), reason=reason,
        data=json.loads(json.dumps(data or {}, default=str)),
        created_at=utc_now(), prev_hash=prev,
    )
    event.hash = _digest(prev, event)
    db.add(event)
    db.flush()
    return event


def verify_chain(db: Session, scope: str) -> dict:
    prev, count = GENESIS, 0
    for event in db.scalars(select(AuditEvent).where(AuditEvent.scope == scope).order_by(AuditEvent.id)):
        if event.prev_hash != prev or event.hash != _digest(prev, event):
            return {"valid": False, "events": count, "broken_at": event.id}
        prev, count = event.hash, count + 1
    return {"valid": True, "events": count, "broken_at": None}
