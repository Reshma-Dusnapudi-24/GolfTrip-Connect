from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from app.core.validation import Label, Worded
from app.core.api import RequestModel

Reason = Annotated[Worded, Field(min_length=5, max_length=1000)]


class HoleIn(RequestModel):
    number: int = Field(ge=1, le=18)
    par: int = Field(ge=3, le=6)
    stroke_index: int = Field(ge=1, le=18)


class TeeIn(RequestModel):
    name: Label = Field(min_length=1, max_length=40)
    rating: Decimal = Field(ge=25, le=85, max_digits=4, decimal_places=1)
    slope: int = Field(ge=55, le=155)
    yards: int | None = Field(default=None, ge=500, le=9000)


class ScorecardIn(RequestModel):
    source: Label = Field(min_length=3, max_length=300)
    is_synthetic: bool = False
    holes: list[HoleIn]
    tees: list[TeeIn] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def complete(self):
        expected = list(range(1, len(self.holes) + 1))
        if len(expected) not in (9, 18):
            raise ValueError("A scorecard needs 9 or 18 holes")
        if [h.number for h in self.holes] != expected:
            raise ValueError("Holes must be numbered in order with none missing or repeated")
        if sorted(h.stroke_index for h in self.holes) != expected:
            raise ValueError("Every stroke index must be used exactly once")
        if len({t.name.lower() for t in self.tees}) != len(self.tees):
            raise ValueError("Tee names must be different")
        return self


class CourseIn(ScorecardIn):
    name: Worded = Field(min_length=2, max_length=200)
    location: str | None = Field(default=None, max_length=300)


class HandicapIn(RequestModel):
    participant_id: UUID | None = None  # omit for yourself
    index: Decimal = Field(ge=-10, le=54, max_digits=3, decimal_places=1)
    source: Label = Field(min_length=2, max_length=200)
    method: Literal["official_index", "self_reported", "adjusted"]
    effective_date: date
    adjustment_reason: Reason | None = None


class PlayerIn(RequestModel):
    participant_id: UUID
    tee: str = Field(max_length=40)
    team: Literal["", "A", "B", "C", "D"] = ""
    group: int = Field(default=1, ge=1, le=60)


class GameIn(RequestModel):
    key: str = Field(pattern=r"^[a-z0-9_-]{1,30}$")
    type: Literal["stroke", "stableford", "match", "skins", "nassau", "team"]
    title: Label = Field(min_length=2, max_length=100)
    # Percent of course handicap; 0 plays gross.
    allowance: int = Field(default=100, ge=0, le=100)
    tie: Literal["shared", "countback"] = "shared"
    carry: bool = True
    mode: Literal["best_ball", "aggregate"] = "best_ball"
    count: int = Field(default=1, ge=1, le=4)
    # Omit to include everyone in the round.
    players: list[UUID] | None = None


class RulesIn(RequestModel):
    players: list[PlayerIn] = Field(min_length=1, max_length=200)
    games: list[GameIn] = Field(max_length=12)

    @model_validator(mode="after")
    def unique(self):
        ids = [p.participant_id for p in self.players]
        if len(set(ids)) != len(ids) or len({g.key for g in self.games}) != len(self.games):
            raise ValueError("Players and game keys must not repeat")
        for g in self.games:
            if g.players is not None and (set(g.players) - set(ids) or len(set(g.players)) != len(g.players)):
                raise ValueError("Games can only include players in the round, once each")
        return self


class RoundIn(RulesIn):
    name: Label = Field(min_length=2, max_length=150)
    course_id: UUID
    play_date: date
    reveal: Literal["live", "after_final"] = "live"


class RulesetChange(RulesIn):
    effective_from_hole: int = Field(ge=1, le=18)
    reason: Reason


class ScoreEventIn(RequestModel):
    id: UUID
    player_id: UUID
    hole: int = Field(ge=1, le=18)
    result: Literal["strokes", "picked_up", "cleared"] = "strokes"
    strokes: int | None = Field(default=None, ge=1, le=20)
    parents: list[UUID] = Field(default_factory=list, max_length=50)
    device_seq: int = Field(ge=0)
    recorded_at: AwareDatetime

    @model_validator(mode="after")
    def has_strokes(self):
        if (self.result == "strokes") != (self.strokes is not None):
            raise ValueError("A score needs strokes; other results have none")
        return self


class SyncIn(RequestModel):
    device_id: str = Field(min_length=8, max_length=64)
    # Checked one by one, so a single bad entry never blocks the rest.
    events: list[dict] = Field(min_length=1, max_length=200)


class ResolveConflictIn(RequestModel):
    result: Literal["strokes", "picked_up", "cleared"] = "strokes"
    strokes: int | None = Field(default=None, ge=1, le=20)
    reason: Reason


class ReasonIn(RequestModel):
    reason: Reason
