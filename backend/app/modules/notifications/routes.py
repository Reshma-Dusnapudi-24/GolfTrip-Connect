from datetime import datetime
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, update

from app.core.api import DB, CurrentUser, denied, utc_now
from app.modules.notifications.models import Notification

router = APIRouter(prefix="/notifications", tags=["Notifications"])


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trip_id: UUID | None
    kind: str
    title: str
    body: str
    link: str | None
    created_at: datetime
    read_at: datetime | None


@router.get("")
def list_notifications(db: DB, user: CurrentUser, limit: int = 30) -> dict:
    items = db.scalars(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc()).limit(min(max(limit, 1), 100))
    )
    unread = db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)))
    return {"items": [NotificationOut.model_validate(n) for n in items], "unread": unread}


@router.post("/{notification_id}/read", status_code=204)
def mark_read(notification_id: UUID, db: DB, user: CurrentUser) -> None:
    result = db.execute(update(Notification).where(
        Notification.id == notification_id, Notification.user_id == user.id
    ).values(read_at=func.coalesce(Notification.read_at, utc_now())))
    if not result.rowcount:
        raise denied()
    db.commit()


@router.post("/read-all", status_code=204)
def mark_all_read(db: DB, user: CurrentUser) -> None:
    db.execute(update(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None)).values(read_at=utc_now()))
    db.commit()
