from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import AwareDatetime, Field, HttpUrl, field_validator, model_validator

from app.core.validation import Label, Worded
from app.core.api import RequestModel

Kind = Literal["destination", "course", "lodging", "itinerary", "package"]
Method = Literal["approval", "single", "ranked", "score", "availability"]
Reason = Literal[
    "price", "dates", "travel_time", "direct_flight", "course_quality", "difficulty", "lodging",
    "room", "amenities", "nightlife", "dining", "loyalty", "accessibility", "other",
]
Justification = Annotated[Worded, Field(min_length=10, max_length=2000)]
ZONES = available_timezones()


class DecisionCreate(RequestModel):
    title: Label = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    category: Kind = "destination"
    method: Method = "ranked"
    reveal: Literal["after_close", "live"] = "after_close"
    score_max: int = Field(default=5, ge=3, le=10)
    allow_golfer_options: bool = True
    deadline: AwareDatetime
    time_zone: str

    @field_validator("time_zone")
    @classmethod
    def known_zone(cls, value: str) -> str:
        if value not in ZONES:
            raise ValueError("Unknown time zone")
        return value


class Attachment(RequestModel):
    label: Label = Field(min_length=1, max_length=120)
    url: HttpUrl


class LateAction(RequestModel):
    """BR-05: what happens to a vote already under way when options change."""

    late_action: Literal["reopen", "extend", "justify"] | None = None
    new_deadline: AwareDatetime | None = None
    justification: Justification | None = None


class OptionBase(LateAction):
    title: Label = Field(min_length=2, max_length=200)
    kind: Kind
    source_name: Label = Field(min_length=2, max_length=200)
    source_url: HttpUrl | None = None
    source_checked_at: AwareDatetime | None = None
    expires_at: AwareDatetime | None = None
    price_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    price_basis: Literal["per_person", "group", "unknown"] = "unknown"
    price_is_estimate: bool = True
    inclusions: str | None = Field(default=None, max_length=2000)
    exclusions: str | None = Field(default=None, max_length=2000)
    start_date: date | None = None
    end_date: date | None = None
    travel_minutes: int | None = Field(default=None, ge=0, le=10000)
    golf_rounds: int | None = Field(default=None, ge=0, le=30)
    lodging: str | None = Field(default=None, max_length=300)
    cancellation: str | None = Field(default=None, max_length=500)
    loyalty_benefits: str | None = Field(default=None, max_length=500)
    attachments: list[Attachment] = Field(default_factory=list, max_length=8)

    @field_validator("source_checked_at")
    @classmethod
    def not_ahead(cls, value):
        if value and value > datetime.now(timezone.utc) + timedelta(minutes=5):
            raise ValueError("A price cannot have been checked in the future")
        return value

    @model_validator(mode="after")
    def consistent(self):
        if (self.price_amount is None) != (self.price_basis == "unknown"):
            raise ValueError("A price needs a basis, and a basis needs a price")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("End date cannot be before start date")
        return self


class OptionCreate(OptionBase):
    decision_id: UUID


class ReasonIn(RequestModel):
    code: Reason
    option_id: UUID | None = None


class ConstraintIn(RequestModel):
    kind: Literal["date", "budget", "mobility", "room", "travel"]
    detail: Worded = Field(min_length=3, max_length=500)


class ConditionIn(RequestModel):
    option_id: UUID
    acceptable_if: str | None = Field(default=None, max_length=500)
    max_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)

    @model_validator(mode="after")
    def not_empty(self):
        if not self.acceptable_if and self.max_price is None:
            raise ValueError("State a condition or a maximum price")
        return self


class VoteIn(RequestModel):
    options_version: int
    ballot: dict[UUID, bool | int | Literal["yes", "maybe", "no"]] = Field(min_length=1, max_length=50)
    reasons: list[ReasonIn] = Field(default_factory=list, max_length=30)
    constraints: list[ConstraintIn] = Field(default_factory=list, max_length=10)
    conditions: list[ConditionIn] = Field(default_factory=list, max_length=20)
    note: str | None = Field(default=None, max_length=2000)
    note_visibility: Literal["group", "organizer"] = "group"


class DeadlineIn(RequestModel):
    deadline: AwareDatetime
    reason: Justification


class ReasonedIn(RequestModel):
    reason: Justification


class FinalizeIn(RequestModel):
    outcome_option_id: UUID
    rationale: Justification
    low_participation_reason: Justification | None = None
    apply_to_trip: bool = False


