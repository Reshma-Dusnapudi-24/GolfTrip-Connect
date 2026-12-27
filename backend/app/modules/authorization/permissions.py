from enum import StrEnum


class Permission(StrEnum):

    # Group management
    GROUP_CREATE = "group:create"
    GROUP_VIEW = "group:view"
    GROUP_UPDATE = "group:update"
    GROUP_INVITE = "group:invite"
    GROUP_MANAGE_MEMBERS = "group:manage_members"

    # Trip management
    TRIP_CREATE = "trip:create"
    TRIP_VIEW = "trip:view"
    TRIP_UPDATE = "trip:update"
    TRIP_MANAGE_PARTICIPANTS = "trip:manage_participants"
    TRIP_MANAGE_ROLES = "trip:manage_roles"
    TRIP_CLOSE = "trip:close"
    TRIP_RSVP = "trip:rsvp"

    # Decision management
    DECISION_VIEW = "decision:view"
    DECISION_CREATE = "decision:create"
    DECISION_ADD_OPTION = "decision:add_option"
    DECISION_VOTE = "decision:vote"
    DECISION_REOPEN = "decision:reopen"
    DECISION_FINALIZE = "decision:finalize"
    DECISION_VIEW_PRIVATE_NOTES = "decision:view_private_notes"

    # Planning and itinerary
    ITINERARY_VIEW = "itinerary:view"
    ITINERARY_MANAGE = "itinerary:manage"
    ROOM_ASSIGNMENT_MANAGE = "room_assignment:manage"
    RIDE_ASSIGNMENT_MANAGE = "ride_assignment:manage"

    # Financial management
    FINANCE_VIEW_OWN = "finance:view_own"
    FINANCE_VIEW_ALL = "finance:view_all"
    FINANCE_MANAGE_COSTS = "finance:manage_costs"
    FINANCE_ALLOCATE = "finance:allocate"
    FINANCE_APPROVE_ALLOCATION = "finance:approve_allocation"
    FINANCE_RECONCILE = "finance:reconcile"
    FINANCE_EXPORT = "finance:export"
    FINANCE_MANAGE_ADJUSTMENTS = "finance:manage_adjustments"

    # External payment records
    PAYMENT_RECORD_OWN = "payment:record_own"
    PAYMENT_CONFIRM = "payment:confirm"
    PAYMENT_REJECT = "payment:reject"
    PAYMENT_DISPUTE_OWN = "payment:dispute_own"
    PAYMENT_SEND_REMINDER = "payment:send_reminder"

    # Golf management
    GOLF_ROUND_VIEW = "golf_round:view"
    GOLF_ROUND_MANAGE = "golf_round:manage"
    GOLF_RULESET_MANAGE = "golf_ruleset:manage"
    HANDICAP_MANAGE_OWN = "handicap:manage_own"

    # Scoring
    SCORE_VIEW = "score:view"
    SCORE_SUBMIT = "score:submit"
    SCORE_SYNC = "score:sync"
    SCORE_RESOLVE_CONFLICT = "score:resolve_conflict"
    SCORE_FINALIZE = "score:finalize"

    # Games
    GAME_VIEW = "game:view"
    GAME_MANAGE = "game:manage"
    GAME_FINALIZE = "game:finalize"

    # Memories
    MEMORY_VIEW = "memory:view"
    MEMORY_CONTRIBUTE = "memory:contribute"
    MEMORY_MANAGE = "memory:manage"
    MEMORY_APPROVE_RECAP = "memory:approve_recap"

    # Notifications
    NOTIFICATION_VIEW_OWN = "notification:view_own"
    NOTIFICATION_SEND = "notification:send"

    # AI assistance
    AI_REQUEST_SUMMARY = "ai:request_summary"
    AI_REVIEW_OUTPUT = "ai:review_output"

    # Audit and operations
    AUDIT_VIEW = "audit:view"
    OPERATIONS_MONITOR = "operations:monitor"
    OPERATIONS_SUPPORT = "operations:support"

    # Commercial integrations
    COMMERCE_VIEW = "commerce:view"
    COMMERCE_MANAGE = "commerce:manage"
