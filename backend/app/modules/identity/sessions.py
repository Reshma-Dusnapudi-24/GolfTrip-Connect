"""Refresh sessions, email verification and login throttling."""

import hashlib
import secrets
import time
from collections import defaultdict, deque
from datetime import timedelta
from threading import Lock
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.identity.models import EmailVerification, RefreshSession, User


def _now():
    from app.core.api import utc_now  # local import avoids a cycle with identity.dependencies
    return utc_now()


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def open_session(db: Session, user_id: UUID) -> str:
    token = secrets.token_urlsafe(32)
    db.add(RefreshSession(user_id=user_id, token_hash=_hash(token),
                          expires_at=_now() + timedelta(days=settings.REFRESH_SESSION_DAYS)))
    db.commit()
    return token


def user_for_session(db: Session, token: str | None) -> User:
    user = None
    if token:
        user = db.scalar(select(User).join(RefreshSession, RefreshSession.user_id == User.id).where(
            RefreshSession.token_hash == _hash(token), RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > _now(), User.is_active.is_(True)))
    if user is None:
        raise HTTPException(401, "Session expired")
    return user


def close_session(db: Session, token: str | None) -> None:
    if token:
        db.execute(update(RefreshSession).where(RefreshSession.token_hash == _hash(token))
                   .values(revoked_at=_now()))
        db.commit()


def request_verification(db: Session, user: User) -> None:
    from app.modules.notifications.service import publish

    if user.is_email_verified:
        return
    token = secrets.token_urlsafe(32)
    db.add(EmailVerification(user_id=user.id, token_hash=_hash(token), expires_at=_now() + timedelta(hours=24)))
    # The token goes only to the mailbox, never into an API response.
    publish(db, "email", {
        "to": user.email, "subject": "Confirm your email for GolfTrip Connect",
        "body": f"Open this link to confirm your email:\n{settings.FRONTEND_URL}/verify-email#token={token}",
    })
    db.commit()


def confirm_verification(db: Session, token: str) -> None:
    record = db.scalar(select(EmailVerification).where(
        EmailVerification.token_hash == _hash(token)).with_for_update())
    if record is None or record.used_at or record.expires_at <= _now():
        raise HTTPException(400, "This verification link is invalid or has expired")
    record.used_at = _now()
    db.execute(update(User).where(User.id == record.user_id).values(is_email_verified=True))
    db.commit()


class LoginThrottle:
    """Sliding window of failures per address and email.

    In-process: enough for one API process; move to shared storage before scaling out.
    """

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def _recent(self, key: str) -> deque[float]:
        window = self._failures[key]
        while window and window[0] < time.monotonic() - settings.LOGIN_WINDOW_SECONDS:
            window.popleft()
        return window

    def check(self, key: str) -> None:
        with self._lock:
            if len(self._recent(key)) >= settings.LOGIN_MAX_FAILURES:
                raise HTTPException(429, "Too many attempts. Try again in a few minutes.",
                                    headers={"Retry-After": str(settings.LOGIN_WINDOW_SECONDS)})

    def fail(self, key: str) -> None:
        with self._lock:
            self._recent(key).append(time.monotonic())

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


throttle = LoginThrottle()
