from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.database.session import get_db
from app.modules.identity import sessions
from app.modules.identity.auth_service import authenticate_user
from app.modules.identity.dependencies import get_current_user
from app.modules.identity.models import User
from app.modules.identity.schemas import TokenResponse, UserLogin, UserRegister, UserResponse
from app.modules.identity.service import register_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

COOKIE = "golftrip_session"
SessionCookie = Annotated[str | None, Cookie(alias=COOKIE)]


class VerifyEmail(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=32, max_length=200)


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED,
             summary="Register a new user")
def register(payload: UserRegister, db: Session = Depends(get_db)):
    user = register_user(db, payload)
    sessions.request_verification(db, user)
    return user


@router.post("/login", response_model=TokenResponse, summary="Login and receive an access token")
def login(payload: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    key = f"{request.client.host if request.client else '-'}|{payload.email}"
    sessions.throttle.check(key)
    try:
        result = authenticate_user(db, payload)
    except HTTPException:
        sessions.throttle.fail(key)
        raise
    sessions.throttle.reset(key)
    # HttpOnly and SameSite=Strict: unreadable by scripts, never sent cross-site.
    response.set_cookie(
        COOKIE, sessions.open_session(db, result.user.id), httponly=True, samesite="strict",
        secure=settings.APP_ENV != "development", path="/api/auth",
        max_age=settings.REFRESH_SESSION_DAYS * 86400,
    )
    return result


@router.post("/refresh", response_model=TokenResponse, summary="Exchange the session cookie for a new token")
def refresh(token: SessionCookie = None, db: Session = Depends(get_db)):
    user = sessions.user_for_session(db, token)
    return TokenResponse(
        access_token=create_access_token(user.id), token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, user=UserResponse.model_validate(user),
    )


@router.post("/logout", status_code=204, summary="End the session")
def logout(response: Response, token: SessionCookie = None, db: Session = Depends(get_db)):
    sessions.close_session(db, token)
    response.delete_cookie(COOKIE, path="/api/auth")


@router.post("/verify-email", status_code=204, summary="Confirm an email address")
def verify_email(payload: VerifyEmail, db: Session = Depends(get_db)):
    sessions.confirm_verification(db, payload.token)


@router.post("/verify-email/resend", status_code=204, summary="Send a new verification link")
def resend_verification(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    sessions.request_verification(db, user)


@router.get("/me", response_model=UserResponse, summary="Get authenticated user profile")
def get_profile(current_user: User = Depends(get_current_user)):
    return current_user
