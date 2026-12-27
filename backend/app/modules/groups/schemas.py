from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    EmailStr,
    model_validator,
)


from app.core.validation import GroupName, SafeInput

class GroupRole(StrEnum):
    ORGANIZER = "organizer"
    CO_ORGANIZER = "co_organizer"
    PLAYER = "player"


class GroupCreate(SafeInput):
    model_config = ConfigDict(extra="forbid")

    name: GroupName = Field(
        min_length=1,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if isinstance(value, str):
            return value.strip()

        return value


class GroupUpdate(SafeInput):
    model_config = ConfigDict(extra="forbid")

    name: GroupName | None = Field(
        default=None,
        min_length=1,
        max_length=150,
    )

    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    @field_validator("name", mode="before")
    @classmethod
    def normalize_name(cls, value):
        if value is None:
            raise ValueError("Group name cannot be null")

        if isinstance(value, str):
            return value.strip()

        return value


class GroupResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    created_by: UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime


class GroupListItem(GroupResponse):
    role: GroupRole


class GroupListResponse(BaseModel):
    items: list[GroupListItem]
    total: int = Field(ge=0)


class GroupMemberAdd(SafeInput):
    model_config = ConfigDict(extra="forbid")

    user_id: UUID | None = None
    email: EmailStr | None = None
    role: GroupRole = GroupRole.PLAYER

    @model_validator(mode="after")
    def validate_identifier(self):
        if (self.user_id is None) == (self.email is None):
            raise ValueError(
                "Provide exactly one of user_id or email"
            )

        return self


class GroupMemberRoleUpdate(SafeInput):
    model_config = ConfigDict(extra="forbid")

    role: GroupRole


class GroupMemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    group_id: UUID
    user_id: UUID
    role: GroupRole
    is_active: bool
    joined_at: datetime
    updated_at: datetime


class GroupMemberListItem(GroupMemberResponse):
    first_name: str
    last_name: str
    display_name: str


class GroupMemberListResponse(BaseModel):
    items: list[GroupMemberListItem]
    total: int = Field(ge=0)
