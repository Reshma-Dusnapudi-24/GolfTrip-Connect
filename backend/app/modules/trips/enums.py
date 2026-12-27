from enum import StrEnum


class TripStatus(StrEnum):
    DRAFT = "draft"
    PLANNING = "planning"
    CONFIRMED = "confirmed"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class TripRole(StrEnum):
    ORGANIZER = "organizer"
    CO_ORGANIZER = "co_organizer"
    FINANCIAL_COORDINATOR = "financial_coordinator"
    CAPTAIN = "captain"
    PLAYER = "player"
    GUEST = "guest"
    SPECTATOR = "spectator"


class RSVPStatus(StrEnum):
    INVITED = "invited"
    VIEWED = "viewed"
    INTERESTED = "interested"
    CONFIRMED = "confirmed"
    DECLINED = "declined"
    WAITLISTED = "waitlisted"
