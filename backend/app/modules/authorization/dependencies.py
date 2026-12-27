from uuid import UUID

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db

from app.modules.identity.models import User

from app.modules.identity.dependencies import (
    get_current_user,
)

from app.modules.authorization.models import GroupMembership
from app.modules.authorization.permissions import Permission

from app.modules.authorization.service import (
    require_group_permission,
)


def require_group_access(permission: Permission):

    def dependency(
        group_id: UUID,
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> GroupMembership:

        return require_group_permission(
            db=db,
            user_id=current_user.id,
            group_id=group_id,
            permission=permission,
        )

    return dependency
