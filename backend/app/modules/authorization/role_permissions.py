"""Role to permission mapping.

Everyone who travels on a trip is also a golfer: organizers, co-organizers,
financial coordinators and captains vote, RSVP, owe money and score like any
other player, so their roles extend PLAYER. Guests and spectators do not: they
never receive itinerary, voting-note or financial permissions (BR-14, FIN-017).
"""

from app.modules.authorization.enums import Role
from app.modules.authorization.permissions import Permission

P = Permission

FINANCE_MANAGEMENT = frozenset({
    P.FINANCE_VIEW_ALL, P.FINANCE_MANAGE_COSTS, P.FINANCE_ALLOCATE,
    P.FINANCE_APPROVE_ALLOCATION, P.FINANCE_RECONCILE, P.FINANCE_EXPORT,
    P.FINANCE_MANAGE_ADJUSTMENTS, P.PAYMENT_CONFIRM, P.PAYMENT_REJECT,
    P.PAYMENT_SEND_REMINDER,
})

PLAYER = frozenset({
    P.GROUP_VIEW, P.TRIP_VIEW, P.TRIP_RSVP, P.DECISION_VIEW, P.DECISION_VOTE,
    P.ITINERARY_VIEW, P.FINANCE_VIEW_OWN, P.PAYMENT_RECORD_OWN,
    P.PAYMENT_DISPUTE_OWN, P.GOLF_ROUND_VIEW, P.HANDICAP_MANAGE_OWN,
    P.SCORE_VIEW, P.SCORE_SUBMIT, P.SCORE_SYNC, P.GAME_VIEW, P.MEMORY_VIEW,
    P.MEMORY_CONTRIBUTE, P.NOTIFICATION_VIEW_OWN, P.COMMERCE_VIEW,
})

CO_ORGANIZER = PLAYER | {
    P.TRIP_UPDATE, P.TRIP_MANAGE_PARTICIPANTS, P.DECISION_CREATE,
    P.DECISION_ADD_OPTION, P.ITINERARY_MANAGE, P.ROOM_ASSIGNMENT_MANAGE,
    P.RIDE_ASSIGNMENT_MANAGE, P.GOLF_ROUND_MANAGE,
}

ORGANIZER = CO_ORGANIZER | FINANCE_MANAGEMENT | {
    P.GROUP_UPDATE, P.GROUP_INVITE, P.GROUP_MANAGE_MEMBERS, P.TRIP_CREATE,
    P.TRIP_MANAGE_ROLES, P.TRIP_CLOSE, P.DECISION_REOPEN, P.DECISION_FINALIZE,
    P.DECISION_VIEW_PRIVATE_NOTES, P.GOLF_RULESET_MANAGE,
    P.SCORE_RESOLVE_CONFLICT, P.SCORE_FINALIZE, P.GAME_MANAGE, P.GAME_FINALIZE,
    P.MEMORY_MANAGE, P.MEMORY_APPROVE_RECAP, P.NOTIFICATION_SEND,
    P.AI_REQUEST_SUMMARY, P.AI_REVIEW_OUTPUT, P.AUDIT_VIEW,
}

ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.ORGANIZER: frozenset(ORGANIZER),
    Role.CO_ORGANIZER: frozenset(CO_ORGANIZER),
    # A distinct role from organizer.
    Role.FINANCIAL_COORDINATOR: PLAYER | FINANCE_MANAGEMENT,
    Role.CAPTAIN: PLAYER,
    Role.PLAYER: PLAYER,
    Role.GUEST: frozenset({
        P.TRIP_VIEW, P.TRIP_RSVP, P.GOLF_ROUND_VIEW, P.SCORE_VIEW, P.GAME_VIEW,
        P.NOTIFICATION_VIEW_OWN,
    }),
    Role.SPECTATOR: frozenset({P.SCORE_VIEW, P.GAME_VIEW}),
    Role.OPERATIONS: frozenset({P.OPERATIONS_MONITOR, P.OPERATIONS_SUPPORT}),
}


def role_has_permission(role: Role, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def get_role_permissions(role: Role) -> frozenset[Permission]:
    return ROLE_PERMISSIONS.get(role, frozenset())
