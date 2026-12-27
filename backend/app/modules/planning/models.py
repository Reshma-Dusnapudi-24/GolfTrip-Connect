from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ItineraryItem(Base):
    __tablename__ = "itinerary_items"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(300))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    time_zone: Mapped[str] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    # Empty means everyone; otherwise only these participant IDs (and organizers) see it.
    participant_ids: Mapped[list] = mapped_column(JSONB, default=list)
    version: Mapped[int] = mapped_column(Integer, default=1)
    cancelled: Mapped[bool] = mapped_column(default=False)


class ItineraryChange(Base):
    __tablename__ = "itinerary_changes"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("itinerary_items.id", ondelete="RESTRICT"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    changes: Mapped[dict] = mapped_column(JSONB)
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TripResource(Base):
    """A room or a ride: something with places that golfers are assigned to."""

    __tablename__ = "trip_resources"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(10))
    place: Mapped[str] = mapped_column(String(200))  # property, or pickup point and route
    name: Mapped[str] = mapped_column(String(120))   # room name, or vehicle
    room_type: Mapped[str | None] = mapped_column(String(20))
    beds: Mapped[str | None] = mapped_column(String(120))
    capacity: Mapped[int] = mapped_column(Integer)
    departs_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    active: Mapped[bool] = mapped_column(default=True)


class ResourceAssignment(Base):
    __tablename__ = "resource_assignments"
    __table_args__ = (UniqueConstraint("resource_id", "participant_id"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("trip_resources.id", ondelete="CASCADE"))
    participant_id: Mapped[UUID] = mapped_column(ForeignKey("trip_participants.id", ondelete="CASCADE"), index=True)
    nights: Mapped[int | None] = mapped_column(Integer)


class ParticipantTravel(Base):
    """Private to the golfer and the people who plan the trip."""

    __tablename__ = "participant_travel"

    participant_id: Mapped[UUID] = mapped_column(ForeignKey("trip_participants.id", ondelete="CASCADE"), primary_key=True)
    arrival: Mapped[dict | None] = mapped_column(JSONB)
    departure: Mapped[dict | None] = mapped_column(JSONB)
    room_request: Mapped[str | None] = mapped_column(String(500))
    ride_request: Mapped[str | None] = mapped_column(String(500))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
