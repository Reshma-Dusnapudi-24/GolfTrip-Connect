from datetime import datetime
from uuid import UUID

from sqlalchemy import String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.modules.finance.models import created, fk, pk


class TripDocument(Base):
    """A link the group needs on the trip. Guests and spectators never receive these."""

    __tablename__ = "trip_documents"

    id: Mapped[UUID] = pk()
    trip_id: Mapped[UUID] = fk("trips.id")
    title: Mapped[str] = mapped_column(String(150))
    url: Mapped[str] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(String(500))
    added_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class NotificationPreference(Base):
    """What may also be sent by email. In-app notices are always kept, so nothing is missed."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    email: Mapped[bool] = mapped_column(default=True)
    muted: Mapped[list] = mapped_column(JSONB, default=list)


class GameDefinitionVersion(Base):
    """A verified, frozen definition of one game (append-only)."""

    __tablename__ = "game_definition_versions"
    __table_args__ = (UniqueConstraint("type", "version"),)

    id: Mapped[UUID] = pk()
    type: Mapped[str] = mapped_column(String(20))
    version: Mapped[int]
    name: Mapped[str] = mapped_column(String(80))
    rules: Mapped[list] = mapped_column(JSONB)
    common: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created()
