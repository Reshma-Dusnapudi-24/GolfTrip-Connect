from app.modules.authorization.enums import ScopeType
from app.modules.authorization.permissions import Permission


GROUP_PERMISSIONS = frozenset({
    Permission.GROUP_VIEW,
    Permission.GROUP_UPDATE,
    Permission.GROUP_INVITE,
    Permission.GROUP_MANAGE_MEMBERS,
    Permission.TRIP_CREATE,
})


TEAM_PERMISSIONS = frozenset({
    Permission.GOLF_ROUND_VIEW,
    Permission.SCORE_VIEW,
    Permission.SCORE_SUBMIT,
    Permission.SCORE_SYNC,
    Permission.GAME_VIEW,
})


PLATFORM_PERMISSIONS = frozenset({
    Permission.OPERATIONS_MONITOR,
    Permission.OPERATIONS_SUPPORT,
})


TRIP_PERMISSIONS = frozenset(
    permission
    for permission in Permission
    if permission not in GROUP_PERMISSIONS
    and permission not in PLATFORM_PERMISSIONS
    and permission != Permission.GROUP_CREATE
)


SCOPE_PERMISSIONS = {
    ScopeType.GROUP: GROUP_PERMISSIONS,
    ScopeType.TRIP: TRIP_PERMISSIONS,
    ScopeType.TEAM: TEAM_PERMISSIONS,
    ScopeType.PLATFORM: PLATFORM_PERMISSIONS,
}


def is_permission_allowed_in_scope(
    permission: Permission,
    scope: ScopeType,
) -> bool:

    return permission in SCOPE_PERMISSIONS.get(
        scope,
        frozenset(),
    )
