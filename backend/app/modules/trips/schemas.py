from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.core.validation import Label, SafeInput
from app.modules.trips.enums import (
    TripStatus,
    TripRole,
    RSVPStatus,
)


class RequestSchema(SafeInput):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class ResponseSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


CURRENCIES = frozenset("""AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN BWP BYN BZD CAD CDF
CHF CLP CNY COP CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG
HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD
MMK MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF
SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES
VND VUV WST XAF XCD XOF XPF YER ZAR ZMW ZWG""".split())


def real_currency(value):
    if value is not None and value not in CURRENCIES:
        raise ValueError("Use a real currency code, such as USD or EUR")
    return value


class TripCreate(RequestSchema):
    group_id: UUID
    name: Label = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    destination: str | None = Field(default=None, max_length=250)
    start_date: date | None = None
    end_date: date | None = None
    capacity: int | None = Field(
        default=None, gt=0, le=2147483647, strict=True
    )
    currency: str = Field(default="USD", min_length=3, max_length=3)
    # Journey stage 1. Proposals only: none of these creates a financial obligation.
    budget_per_person: Decimal | None = Field(default=None, ge=0, le=1_000_000, decimal_places=2)
    trip_character: str | None = Field(default=None, max_length=200)
    proposed_origins: str | None = Field(default=None, max_length=300)
    my_origin: str | None = Field(default=None, max_length=120)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value):
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("currency")
    @classmethod
    def known_currency(cls, value):
        return real_currency(value)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):
        if not value.isascii() or not value.isalpha():
            raise ValueError("Currency must contain three letters")
        return value

    @model_validator(mode="after")
    def validate_dates(self) -> Self:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("End date cannot be before start date")
        return self


class TripUpdate(RequestSchema):
    name: Label | None = Field(
        default=None, min_length=1, max_length=150
    )
    description: str | None = Field(default=None, max_length=5000)
    destination: str | None = Field(default=None, max_length=250)
    start_date: date | None = None
    end_date: date | None = None
    capacity: int | None = Field(
        default=None, gt=0, le=2147483647, strict=True
    )
    currency: str | None = Field(
        default=None, min_length=3, max_length=3
    )

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value):
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("currency")
    @classmethod
    def known_currency(cls, value):
        return real_currency(value)

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):
        if value is not None:
            if not value.isascii() or not value.isalpha():
                raise ValueError("Currency must contain three letters")
        return value

    @model_validator(mode="after")
    def validate_update(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("At least one field must be provided")

        for field in ("name", "currency"):
            if (
                field in self.model_fields_set
                and getattr(self, field) is None
            ):
                raise ValueError(f"{field} cannot be null")

        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("End date cannot be before start date")

        return self


class TripResponse(ResponseSchema):
    id: UUID
    group_id: UUID
    created_by: UUID
    name: str
    description: str | None
    destination: str | None
    start_date: date | None
    end_date: date | None
    capacity: int | None
    currency: str
    status: TripStatus
    is_active: bool
    created_at: datetime
    updated_at: datetime


class TripListResponse(ResponseSchema):
    items: list[TripResponse]
    total: int = Field(ge=0)
    limit: int = Field(gt=0)
    offset: int = Field(ge=0)


class TripStatusUpdate(RequestSchema):
    status: TripStatus
    reason: str | None = Field(default=None, max_length=1000)


class TripParticipantCreate(RequestSchema):
    user_id: UUID
    role: TripRole = TripRole.PLAYER


class TripParticipantsBulkCreate(RequestSchema):
    user_ids: list[UUID] = Field(min_length=1, max_length=200)


class TripParticipantsBulkResponse(ResponseSchema):
    added: list[UUID]
    restored: list[UUID]
    already_on_trip: list[UUID]


class TripParticipantRoleUpdate(RequestSchema):
    role: TripRole
    reason: str | None = Field(default=None, max_length=1000)


class TripParticipantResponse(ResponseSchema):
    id: UUID
    trip_id: UUID
    user_id: UUID
    role: TripRole
    rsvp_status: RSVPStatus
    is_active: bool
    joined_at: datetime
    updated_at: datetime


class TripInvitationCreate(RequestSchema):
    invited_user_id: UUID | None = None
    invited_email: str | None = Field(default=None, max_length=320)

    role: Literal["player", "guest", "spectator"] = "player"

    expires_in_hours: int = Field(
        default=72, ge=1, le=168, strict=True
    )

    @field_validator("invited_email")
    @classmethod
    def validate_email(cls, value):
        if value is None:
            return None

        value = value.strip()

        if (
            value.count("@") != 1
            or any(char.isspace() for char in value)
        ):
            raise ValueError("Invalid email address")

        local, domain = value.rsplit("@", 1)

        if (
            not local
            or not domain
            or "." not in domain
            or any(not part for part in domain.split("."))
        ):
            raise ValueError("Invalid email address")

        return value

    @model_validator(mode="after")
    def validate_target(self) -> Self:
        if (
            self.invited_user_id is None
            and self.invited_email is None
        ):
            raise ValueError("An invited user or email is required")

        if (
            self.invited_user_id is not None
            and self.invited_email is not None
        ):
            raise ValueError("Provide either user ID or email, not both")

        return self


class TripInvitationResponse(ResponseSchema):
    id: UUID
    trip_id: UUID
    role: TripRole
    expires_at: datetime
    viewed_at: datetime | None
    redeemed_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class TripInvitationCreatedResponse(TripInvitationResponse):
    invitation_token: str


class TripInvitationRedeem(RequestSchema):
    token: str = Field(min_length=32, max_length=512)


class TripRSVPUpdate(RequestSchema):
    status: Literal["interested", "confirmed", "declined"]
    reason: str | None = Field(default=None, max_length=1000)


class TripRSVPHistoryResponse(ResponseSchema):
    id: UUID
    participant_id: UUID
    changed_by: UUID | None
    previous_status: RSVPStatus | None
    new_status: RSVPStatus
    reason: str | None
    created_at: datetime
