from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def _created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class Decision(Base):
    __tablename__ = "decisions"
    __table_args__ = (
        CheckConstraint("method IN ('approval','single','ranked','score','availability')", name="ck_decisions_method"),
        CheckConstraint("status IN ('draft','open','closed','finalized')", name="ck_decisions_status"),
        CheckConstraint("reveal IN ('after_close','live')", name="ck_decisions_reveal"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(30))
    method: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    reveal: Mapped[str] = mapped_column(String(20), default="after_close")
    score_max: Mapped[int] = mapped_column(Integer, default=5)
    allow_golfer_options: Mapped[bool] = mapped_column(Boolean, default=True)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    time_zone: Mapped[str] = mapped_column(String(100))
    # Raised by every option change. A ballot older than review_version must be reviewed.
    options_version: Mapped[int] = mapped_column(Integer, default=0)
    review_version: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = _created()


class DecisionOption(Base):
    __tablename__ = "decision_options"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(ForeignKey("decisions.id", ondelete="RESTRICT"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    version: Mapped[int] = mapped_column(Integer, default=1)
    # Votes cast on an older version than this no longer count for this option.
    min_vote_version: Mapped[int] = mapped_column(Integer, default=1)
    withdrawn_reason: Mapped[str | None] = mapped_column(Text)
    late_justification: Mapped[str | None] = mapped_column(Text)
    added_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = _created()


class DecisionOptionVersion(Base):
    """Immutable: editing an option adds a version."""

    __tablename__ = "decision_option_versions"
    __table_args__ = (UniqueConstraint("option_id", "version"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    option_id: Mapped[UUID] = mapped_column(ForeignKey("decision_options.id", ondelete="RESTRICT"))
    version: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))
    source_name: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(String(500))
    source_checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    price_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    price_basis: Mapped[str] = mapped_column(String(20))
    price_is_estimate: Mapped[bool] = mapped_column(Boolean, default=True)
    currency: Mapped[str] = mapped_column(String(3))
    inclusions: Mapped[str | None] = mapped_column(Text)
    exclusions: Mapped[str | None] = mapped_column(Text)
    start_date: Mapped[date | None]
    end_date: Mapped[date | None]
    travel_minutes: Mapped[int | None]
    golf_rounds: Mapped[int | None]
    lodging: Mapped[str | None] = mapped_column(String(300))
    cancellation: Mapped[str | None] = mapped_column(String(500))
    loyalty_benefits: Mapped[str | None] = mapped_column(String(500))
    attachments: Mapped[list] = mapped_column(JSONB, default=list)
    created_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = _created()


class VoteResponse(Base):
    """One row per submission. Revising adds a row; is_current marks the counted one."""

    __tablename__ = "vote_responses"
    __table_args__ = (
        Index("uq_vote_current", "decision_id", "voter_id", unique=True, postgresql_where=text("is_current")),
        UniqueConstraint("decision_id", "voter_id", "revision"),
        CheckConstraint("note_visibility IN ('group','organizer')", name="ck_vote_note_visibility"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(ForeignKey("decisions.id", ondelete="RESTRICT"))
    voter_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    revision: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True)
    method: Mapped[str] = mapped_column(String(20))
    options_version: Mapped[int] = mapped_column(Integer)
    option_versions: Mapped[dict] = mapped_column(JSONB)  # option id -> version shown
    ballot: Mapped[dict] = mapped_column(JSONB)           # option id -> answer
    reasons: Mapped[list] = mapped_column(JSONB, default=list)
    conditions: Mapped[list] = mapped_column(JSONB, default=list)
    note: Mapped[str | None] = mapped_column(Text)
    note_visibility: Mapped[str] = mapped_column(String(20), default="group")
    created_at: Mapped[datetime] = _created()


class VoteConstraint(Base):
    __tablename__ = "vote_constraints"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    response_id: Mapped[UUID] = mapped_column(ForeignKey("vote_responses.id", ondelete="RESTRICT"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    detail: Mapped[str] = mapped_column(String(500))
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DecisionRecord(Base):
    """Immutable outcome. Reopening and finalizing again adds another record."""

    __tablename__ = "decision_records"
    __table_args__ = (UniqueConstraint("decision_id", "number"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(ForeignKey("decisions.id", ondelete="RESTRICT"))
    number: Mapped[int] = mapped_column(Integer)
    outcome_option_id: Mapped[UUID] = mapped_column(ForeignKey("decision_options.id", ondelete="RESTRICT"))
    outcome_title: Mapped[str] = mapped_column(String(200))
    rationale: Mapped[str] = mapped_column(Text)
    overrode_result: Mapped[bool] = mapped_column(Boolean)
    low_participation_reason: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[dict] = mapped_column(JSONB)         # safe for the whole group
    organizer_detail: Mapped[dict] = mapped_column(JSONB)  # blockers and objections in full
    option_snapshot: Mapped[list] = mapped_column(JSONB)
    decided_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = _created()


class OptionSuggestion(Base):
    """A golfer's idea waiting for a planner. It is not on the ballot until approved."""

    __tablename__ = "option_suggestions"
    __table_args__ = (CheckConstraint("status IN ('pending','approved','declined')", name="ck_option_suggestions_status"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    decision_id: Mapped[UUID] = mapped_column(ForeignKey("decisions.id", ondelete="RESTRICT"), index=True)
    suggested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(200))
    details: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    reason: Mapped[str | None] = mapped_column(Text)
    option_id: Mapped[UUID | None] = mapped_column(ForeignKey("decision_options.id", ondelete="RESTRICT"))
    decided_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
