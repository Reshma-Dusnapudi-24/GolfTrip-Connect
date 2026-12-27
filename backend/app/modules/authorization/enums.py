from enum import StrEnum


class Role(StrEnum):
    ORGANIZER = "organizer"
    CO_ORGANIZER = "co_organizer"
    FINANCIAL_COORDINATOR = "financial_coordinator"
    CAPTAIN = "captain"
    PLAYER = "player"
    GUEST = "guest"
    SPECTATOR = "spectator"
    OPERATIONS = "operations"


class ScopeType(StrEnum):
    GROUP = "group"
    TRIP = "trip"
    TEAM = "team"
    PLATFORM = "platform"
