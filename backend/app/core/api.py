"""Shared building blocks for API modules."""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.validation import SafeInput
from app.database.session import get_db
from app.modules.identity.dependencies import get_current_user
from app.modules.identity.models import User

DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


class RequestModel(SafeInput):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def conflict(detail: str) -> HTTPException:
    return HTTPException(409, detail)


def invalid(detail: str) -> HTTPException:
    return HTTPException(422, detail)


def denied() -> HTTPException:
    # Same answer for "missing" and "not yours", so IDs cannot be probed.
    return HTTPException(403, "Unavailable or access denied")
