from app.modules.authorization.enums import Role, ScopeType
from app.modules.authorization.permissions import Permission

from app.modules.authorization.role_permissions import (
    role_has_permission,
)

from app.modules.authorization.policies.scope_policy import (
    is_role_allowed_in_scope,
)

from app.modules.authorization.policies.permission_scope_policy import (
    is_permission_allowed_in_scope,
)


def is_scoped_permission_allowed(
    role: Role,
    scope: ScopeType,
    permission: Permission,
) -> bool:

    return (
        is_role_allowed_in_scope(role, scope)
        and role_has_permission(role, permission)
        and is_permission_allowed_in_scope(permission, scope)
    )
