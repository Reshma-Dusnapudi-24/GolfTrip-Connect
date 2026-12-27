from datetime import datetime, timezone
from secrets import token_urlsafe

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from app.modules.identity.repository import (
    get_user_by_email,
)
from app.modules.identity.schemas import (
    UserLogin,
    TokenResponse,
    UserResponse,
)


DUMMY_PASSWORD_HASH = hash_password(token_urlsafe(32))


def authenticate_user(
    db: Session,
    payload: UserLogin,
) -> TokenResponse:

    user = get_user_by_email(
        db,
        str(payload.email),
    )

    stored_hash = (
        user.password_hash
        if user is not None
        else DUMMY_PASSWORD_HASH
    )

    password_valid = verify_password(
        payload.password,
        stored_hash,
    )

    if (
        user is None
        or not password_valid
        or not user.is_active
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user.last_login_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=(
            settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        ),
        user=UserResponse.model_validate(user),
    )
