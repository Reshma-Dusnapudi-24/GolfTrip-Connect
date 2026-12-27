"""Imports every model so SQLAlchemy metadata and Alembic see all tables."""

from app.modules.identity.models import EmailVerification, RefreshSession, User
from app.modules.groups.models import Group
from app.modules.authorization.models import GroupMembership
from app.modules.trips.models import (
    Trip,
    TripInvitation,
    TripParticipant,
    TripRSVPHistory,
)
from app.modules.audit.models import AuditEvent
from app.modules.notifications.models import Notification, OutboxEvent
from app.modules.decisions.models import (
    Decision, DecisionOption, OptionSuggestion, DecisionOptionVersion, DecisionRecord, VoteConstraint, VoteResponse,
)
from app.modules.preferences.models import PreferenceProfile
from app.modules.workspace.models import GameDefinitionVersion, NotificationPreference, TripDocument
from app.modules.finance.models import (
    CommitmentEntry, FinancialReconciliation, ObligationEntry, ObligationExemption, ObligationTransition, ParticipantObligation,
    PaymentAllocation, PaymentRecord, ResolutionTask, TripCostCommitment, TripFinance, VendorPayment,
)
from app.modules.planning.models import (
    ItineraryChange, ItineraryItem, ParticipantTravel, ResourceAssignment, TripResource,
)
from app.modules.commerce.models import IntentEvent
from app.modules.memories.models import TripMedia, TripRecap
from app.modules.golf.models import (
    CourseVersion, GolfCourse, GolfRound, HandicapSnapshot, RoundResult, RulesetVersion, ScoreConflict, ScoreEvent,
)

__all__ = [
    "GameDefinitionVersion", "NotificationPreference", "TripDocument",
    "IntentEvent", "TripMedia", "TripRecap",
    "CourseVersion", "GolfCourse", "GolfRound", "HandicapSnapshot", "RoundResult",
    "RulesetVersion", "ScoreConflict", "ScoreEvent",
    "CommitmentEntry", "FinancialReconciliation", "ObligationEntry", "ObligationExemption", "ObligationTransition",
    "ParticipantObligation", "PaymentAllocation", "PaymentRecord", "ResolutionTask", "TripCostCommitment",
    "TripFinance", "VendorPayment", "ItineraryChange", "ItineraryItem", "ParticipantTravel", "ResourceAssignment",
    "TripResource",
    "AuditEvent", "Decision", "DecisionOption, OptionSuggestion", "DecisionOptionVersion", "DecisionRecord",
    "EmailVerification", "Group", "GroupMembership",
    "Notification", "OutboxEvent", "PreferenceProfile", "RefreshSession", "Trip",
    "TripInvitation",
    "TripParticipant", "TripRSVPHistory", "User", "VoteConstraint",
    "VoteResponse",
]
