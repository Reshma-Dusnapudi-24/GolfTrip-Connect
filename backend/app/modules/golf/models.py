from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Index, Integer, Numeric, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())


def fk(target: str):
    return mapped_column(ForeignKey(target, ondelete="RESTRICT"), index=True)


class GolfCourse(Base):
    __tablename__ = "golf_courses"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = fk("trips.id")
    name: Mapped[str] = mapped_column(String(200))
    location: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = created()


class CourseVersion(Base):
    """Append-only scorecard. A round keeps the version it started with."""

    __tablename__ = "course_versions"
    __table_args__ = (UniqueConstraint("course_id", "version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    course_id: Mapped[UUID] = fk("golf_courses.id")
    version: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(300))
    is_synthetic: Mapped[bool]
    holes: Mapped[list] = mapped_column(JSONB)
    tees: Mapped[list] = mapped_column(JSONB)
    created_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class HandicapSnapshot(Base):
    __tablename__ = "handicap_snapshots"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    participant_id: Mapped[UUID] = fk("trip_participants.id")
    index: Mapped[Decimal] = mapped_column(Numeric(4, 1))
    source: Mapped[str] = mapped_column(String(200))
    method: Mapped[str] = mapped_column(String(20))
    effective_date: Mapped[date]
    adjustment_reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class GolfRound(Base):
    __tablename__ = "golf_rounds"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = fk("trips.id")
    course_version_id: Mapped[UUID] = fk("course_versions.id")
    name: Mapped[str] = mapped_column(String(150))
    play_date: Mapped[date]
    status: Mapped[str] = mapped_column(String(20), default="setup")  # setup, live, finalized
    reveal: Mapped[str] = mapped_column(String(20), default="live")   # live, after_final
    created_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class RulesetVersion(Base):
    """Append-only. Players, tees, strokes, teams and games from one hole onwards (BR-13)."""

    __tablename__ = "ruleset_versions"
    __table_args__ = (UniqueConstraint("round_id", "version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = fk("golf_rounds.id")
    version: Mapped[int] = mapped_column(Integer)
    effective_from_hole: Mapped[int] = mapped_column(Integer)
    config: Mapped[dict] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class ScoreEvent(Base):
    """Append-only. The ID comes from the scoring device, so a retry can never count twice."""

    __tablename__ = "score_events"
    __table_args__ = (Index("ix_score_events_cell", "round_id", "player_id", "hole"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    round_id: Mapped[UUID] = mapped_column(ForeignKey("golf_rounds.id", ondelete="RESTRICT"))
    player_id: Mapped[UUID] = mapped_column(ForeignKey("trip_participants.id", ondelete="RESTRICT"))
    hole: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(12))      # score, resolution
    result: Mapped[str] = mapped_column(String(12))    # strokes, picked_up, cleared
    strokes: Mapped[int | None] = mapped_column(Integer)
    parents: Mapped[list] = mapped_column(JSONB)
    device_id: Mapped[str] = mapped_column(String(64))
    device_seq: Mapped[int] = mapped_column(BigInteger)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # device clock, information only
    reason: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class ScoreConflict(Base):
    __tablename__ = "score_conflicts"
    __table_args__ = (Index("uq_score_conflict_open", "round_id", "player_id", "hole", unique=True,
                            postgresql_where=text("resolved_at IS NULL")),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = fk("golf_rounds.id")
    player_id: Mapped[UUID] = mapped_column(ForeignKey("trip_participants.id", ondelete="RESTRICT"))
    hole: Mapped[int] = mapped_column(Integer)
    opened_at: Mapped[datetime] = created()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    resolution: Mapped[str | None] = mapped_column(Text)


class RoundResult(Base):
    """Append-only official result, kept with everything needed to recompute it."""

    __tablename__ = "round_results"
    __table_args__ = (UniqueConstraint("round_id", "number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    round_id: Mapped[UUID] = fk("golf_rounds.id")
    number: Mapped[int] = mapped_column(Integer)
    results: Mapped[list] = mapped_column(JSONB)
    basis: Mapped[dict] = mapped_column(JSONB)
    actor_id: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()
