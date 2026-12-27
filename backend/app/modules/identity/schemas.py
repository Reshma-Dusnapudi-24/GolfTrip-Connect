from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
)


from app.core.validation import SafeInput, Worded, phone_number

class UserRegister(SafeInput):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    password: str = Field(
        min_length=15,
        max_length=128,
        repr=False,
    )

    first_name: Worded = Field(
        min_length=1,
        max_length=100,
    )

    last_name: Worded = Field(
        min_length=1,
        max_length=100,
    )

    phone: str | None = Field(
        default=None,
        max_length=30,
    )

    time_zone: str = Field(
        default="UTC",
        max_length=100,
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator(
        "first_name",
        "last_name",
        mode="before",
    )
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value):
        return phone_number(value.strip() if value else value)

    @field_validator("password")
    @classmethod
    def not_only_spaces(cls, value):
        if not value.strip():
            raise ValueError("A password cannot be only spaces")
        return value

    @field_validator("time_zone")
    @classmethod
    def validate_time_zone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Invalid time zone")
        return value


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: EmailStr
    first_name: str
    last_name: str
    phone: str | None
    time_zone: str
    is_active: bool
    is_email_verified: bool
    created_at: datetime
    updated_at: datetime


class UserLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr

    password: str = Field(
        min_length=1,
        max_length=128,
        repr=False,
    )

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value):
        if isinstance(value, str):
            return value.strip().lower()
        return value


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse
