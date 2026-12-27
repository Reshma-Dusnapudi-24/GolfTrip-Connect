import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, model_validator

from app.core.validation import Label, Worded
from app.core.api import RequestModel

Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]


def no_credentials(value: str | None) -> str | None:
    """Refuse anything that looks like a full card or bank account number."""
    for digits in re.findall(r"\d(?:[ -]?\d){11,18}", value or ""):
        number = [int(c) for c in digits if c.isdigit()][::-1]
        checksum = sum(number[::2]) + sum(sum(divmod(2 * d, 10)) for d in number[1::2])
        if checksum % 10 == 0:
            raise ValueError("Never enter a card or account number. Use a short reference instead.")
    if re.search(r"\b(account|acct|a/c|routing|sort code|iban|card)\b\D{0,12}\d(?:[ -]?\d){5,}", value or "", re.I):
        raise ValueError("Never enter a card or account number. Use a short reference instead.")
    if re.search(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}\b", value or ""):
        raise ValueError("Never enter a card or account number. Use a short reference instead.")
    return value


Reason = Annotated[Worded, Field(min_length=5, max_length=1000), AfterValidator(no_credentials)]
SafeText = Annotated[str | None, Field(max_length=200), AfterValidator(no_credentials)]


class CommitmentIn(RequestModel):
    vendor: Worded = Field(min_length=2, max_length=200)
    description: Annotated[Label, AfterValidator(no_credentials)] = Field(min_length=2, max_length=300)
    category: Literal["lodging", "golf", "transport", "meal", "activity", "other"]
    amount: Amount
    currency: str = "USD"
    status: Literal["estimated", "committed"] = "committed"
    deposit_amount: Decimal = Field(default=Decimal(0), ge=0, max_digits=12, decimal_places=2)
    deposit_due: date | None = None
    balance_due: date | None = None
    nonrefundable_after: date | None = None
    cancellation_terms: Annotated[str | None, AfterValidator(no_credentials)] = Field(default=None, max_length=2000)
    responsible_user_id: UUID | None = None
    recipient_user_id: UUID | None = None

    @model_validator(mode="after")
    def consistent(self):
        if self.deposit_amount > self.amount:
            raise ValueError("The deposit cannot exceed the total")
        if self.deposit_amount and not self.deposit_due:
            raise ValueError("A deposit needs a due date")
        # A booked cost is payable, so it needs a date or it could never fall due or be chased.
        if self.status == "committed" and self.deposit_amount < self.amount and not self.balance_due:
            raise ValueError("A booked cost needs the date the balance is due")
        if self.deposit_due and self.balance_due and self.balance_due < self.deposit_due:
            raise ValueError("The balance cannot be due before the deposit")
        return self


class DueDatesIn(RequestModel):
    deposit_due: date | None = None
    balance_due: date | None = None
    reason: Reason

    @model_validator(mode="after")
    def something(self):
        if not self.deposit_due and not self.balance_due:
            raise ValueError("Give at least one date")
        if self.deposit_due and self.balance_due and self.balance_due < self.deposit_due:
            raise ValueError("The balance cannot be due before the deposit")
        return self


class CreditTransferIn(RequestModel):
    request_id: UUID | None = None
    target_obligation_id: UUID
    amount: Amount
    reason: Reason


class CommitmentEntryIn(RequestModel):
    # Sent once per submission, so a retried request is not applied twice.
    request_id: UUID | None = None
    kind: Literal["cost", "organizer_funded", "sponsorship", "benefit", "approved_unallocated"]
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    reason: Reason


class AllocateIn(RequestModel):
    method: Literal["equal", "exact", "percentage", "shares", "room_type", "nights", "rounds", "selected"]
    # Leave empty to include every confirmed golfer, now and in later recalculations.
    participant_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=200)
    # Omit for room_type, nights and rounds to use the trip plan.
    values: dict[UUID, Annotated[Decimal, Field(ge=0, le=10_000_000)]] | None = None
    room_weights: dict[str, Annotated[Decimal, Field(gt=0, le=100)]] = Field(default_factory=dict)
    dry_run: bool = True
    # Required to change existing obligations: proves the caller saw this exact effect.
    effect_id: str | None = None
    reason: Reason | None = None


class VendorPaymentIn(RequestModel):
    # Sent once per submission, so a retried request is not applied twice.
    request_id: UUID | None = None
    amount: Amount
    paid_on: date
    paid_by: UUID | None = None
    reference: SafeText = None


class AdjustmentIn(RequestModel):
    # Sent once per submission, so a retried request is not applied twice.
    request_id: UUID | None = None
    kind: Literal["waiver", "subsidy", "sponsorship", "loyalty_offset", "cancellation_credit", "refund"]
    amount: Amount
    reason: Reason
    reference: SafeText = None


class ExemptionIn(RequestModel):
    participant_id: UUID
    reason: Reason


class PaymentLine(RequestModel):
    obligation_id: UUID
    amount: Amount


class PaymentIn(RequestModel):
    idempotency_key: UUID
    amount: Amount
    paid_on: date
    method_label: Annotated[Worded, AfterValidator(no_credentials)] = Field(min_length=2, max_length=60)
    reference: SafeText = None
    evidence: Annotated[str | None, Field(max_length=1000), AfterValidator(no_credentials)] = None
    # Omit to apply the whole payment to the obligation in the URL.
    allocations: list[PaymentLine] | None = Field(default=None, min_length=1, max_length=50)


class PaymentDecision(RequestModel):
    action: Literal["confirm", "reject", "dispute"]
    reason: Reason | None = None

    @model_validator(mode="after")
    def explained(self):
        if self.action != "confirm" and not self.reason:
            raise ValueError("Explain why")
        return self


class ResolveIn(RequestModel):
    outcome: Literal["confirm", "reject"]
    reason: Reason


class ReasonIn(RequestModel):
    reason: Reason


class CancelIn(RequestModel):
    retained_amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    reason: Reason


class ReconcileIn(RequestModel):
    close: bool = False


class ToleranceIn(RequestModel):
    tolerance: Decimal = Field(ge=0, le=1000, max_digits=6, decimal_places=2)
    reason: Reason


class RemindIn(RequestModel):
    participant_ids: list[UUID] = Field(min_length=1, max_length=200)
