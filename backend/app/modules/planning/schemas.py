import re
from typing import Annotated, Literal
from uuid import UUID
from zoneinfo import available_timezones

from pydantic import AfterValidator, AwareDatetime, Field, field_validator, model_validator

from app.core.validation import Label, Worded
from app.core.api import RequestModel


def known_zone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("Unknown time zone")
    return value


Text500 = Annotated[str | None, Field(max_length=500)]


class ItemIn(RequestModel):
    kind: Literal["round", "lodging", "meal", "travel", "activity", "other"]
    title: Label = Field(min_length=2, max_length=200)
    location: str | None = Field(default=None, max_length=300)
    starts_at: AwareDatetime
    ends_at: AwareDatetime | None = None
    time_zone: Annotated[str, AfterValidator(known_zone)]
    notes: str | None = Field(default=None, max_length=2000)
    # Empty means the whole group.
    participant_ids: list[UUID] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def ordered(self):
        if self.ends_at and self.ends_at <= self.starts_at:
            raise ValueError("The end must be after the start")
        return self


class ItemUpdate(ItemIn):
    # The version being edited, so two planners cannot silently overwrite each other.
    version: int = Field(ge=1)


class CancelItem(RequestModel):
    reason: Worded = Field(min_length=3, max_length=500)


# A PoC rule for this product,: 101, A101, 101A and A-101 are room numbers; words are not.
ROOM_NUMBER = re.compile(r"(?=[A-Za-z0-9-]*[0-9])[A-Za-z0-9]+(-[A-Za-z0-9]+)*")
# Any real configuration names a kind of bed, which also covers whatever is typed under "Other".
BED_WORD = re.compile(r"\b(king|queen|double|twin|single|full|bed|bunk|sofa|sofabed|daybed|futon|cot|crib|rollaway|murphy|mattress)s?\b", re.I)
ROOM_NUMBER_HELP = "Enter a room number such as 101, A101 or A-101"


def is_room_number(value: str) -> bool:
    return len(value) <= 20 and ROOM_NUMBER.fullmatch(value) is not None


class ResourceIn(RequestModel):
    kind: Literal["room", "ride"]
    place: Worded = Field(min_length=2, max_length=200)
    name: Label = Field(min_length=1, max_length=120)
    room_type: Literal["private", "shared", "suite"] | None = None
    beds: str | None = Field(default=None, max_length=120)
    capacity: int = Field(ge=1, le=60)
    departs_at: AwareDatetime | None = None

    @field_validator("name")
    @classmethod
    def room_number(cls, value, info):
        if info.data.get("kind") == "room" and not is_room_number(value):
            raise ValueError(ROOM_NUMBER_HELP)
        return value

    @field_validator("beds")
    @classmethod
    def bed_configuration(cls, value, info):
        if not value:
            return None
        if info.data.get("kind") != "room":
            raise ValueError("Only a room has beds")
        if not BED_WORD.search(value):
            raise ValueError("Say what kind of beds, such as 1 king or bunk beds")
        return value

    @model_validator(mode="after")
    def room_needs_type(self):
        if (self.kind == "room") != (self.room_type is not None):
            raise ValueError("Rooms need a room type; rides do not have one")
        if self.kind == "room" and self.departs_at:
            raise ValueError("Only a ride has a departure time")
        return self


class Assignment(RequestModel):
    participant_id: UUID
    nights: int | None = Field(default=None, ge=1, le=60)


class AssignmentsIn(RequestModel):
    assignments: list[Assignment] = Field(max_length=60)


class Leg(RequestModel):
    mode: Literal["flight", "drive", "train", "other"]
    at: AwareDatetime
    place: Label = Field(min_length=2, max_length=200)
    detail: str | None = Field(default=None, max_length=200)


class TravelIn(RequestModel):
    arrival: Leg | None = None
    departure: Leg | None = None
    room_request: Text500 = None
    ride_request: Text500 = None


class ActionReminder(RequestModel):
    kind: Literal["rsvp", "vote", "travel", "room", "handicap"]
    participant_ids: list[UUID] = Field(min_length=1, max_length=200)
