from app.modules.authorization.enums import Role, ScopeType


ALLOWED_ROLE_SCOPES: dict[Role, frozenset[ScopeType]] = {

    Role.ORGANIZER: frozenset({
        ScopeType.GROUP,
        ScopeType.TRIP,
    }),

    Role.CO_ORGANIZER: frozenset({
        ScopeType.GROUP,
        ScopeType.TRIP,
    }),

    Role.FINANCIAL_COORDINATOR: frozenset({
        ScopeType.TRIP,
    }),

    Role.CAPTAIN: frozenset({
        ScopeType.TRIP,
        ScopeType.TEAM,
    }),

    Role.PLAYER: frozenset({
        ScopeType.GROUP,
        ScopeType.TRIP,
    }),

    Role.GUEST: frozenset({
        ScopeType.TRIP,
    }),

    Role.SPECTATOR: frozenset({
        ScopeType.TRIP,
    }),

    Role.OPERATIONS: frozenset({
        ScopeType.PLATFORM,
    }),
}


def is_role_allowed_in_scope(
    role: Role,
    scope: ScopeType,
) -> bool:

    return scope in ALLOWED_ROLE_SCOPES.get(
        role,
        frozenset(),
    )
