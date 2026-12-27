"""Financial records. Entry, payment, transition and reconciliation tables are
append-only in the database; corrections are new rows. GolfTrip Connect never holds or moves
trip funds (BR-10): payment records describe transactions completed elsewhere.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

Money = Numeric(12, 2)


def pk() -> Mapped[UUID]:
    return mapped_column(primary_key=True, default=uuid4)


def fk(target: str, **kw):
    return mapped_column(ForeignKey(target, ondelete="RESTRICT"), index=True, **kw)


def created() -> Mapped[datetime]:
    # clock_timestamp, not now(): rows written in one transaction must keep their order.
    return mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())


class TripFinance(Base):
    __tablename__ = "trip_finance"

    trip_id: Mapped[UUID] = mapped_column(ForeignKey("trips.id", ondelete="RESTRICT"), primary_key=True)
    tolerance: Mapped[Decimal] = mapped_column(Money, default=Decimal("1.00"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[UUID | None] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))


class TripCostCommitment(Base):
    __tablename__ = "cost_commitments"
    __table_args__ = (
        CheckConstraint("status IN ('estimated','committed','cancelled')", name="ck_commitment_status"),
        CheckConstraint("amount > 0 AND deposit_amount >= 0 AND deposit_amount <= amount", name="ck_commitment_amounts"),
    )

    id: Mapped[UUID] = pk()
    trip_id: Mapped[UUID] = fk("trips.id")
    vendor: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(20))
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20))
    deposit_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal(0))
    deposit_due: Mapped[date | None]
    balance_due: Mapped[date | None]
    nonrefundable_after: Mapped[date | None]
    cancellation_terms: Mapped[str | None] = mapped_column(Text)
    responsible_user_id: Mapped[UUID] = fk("users.id")
    # Who golfers pay: a person on the trip, or the vendor directly.
    recipient_user_id: Mapped[UUID | None] = fk("users.id")
    allocation: Mapped[dict | None] = mapped_column(JSONB)
    created_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class CommitmentEntry(Base):
    """Append-only changes: cost, organizer_funded, sponsorship, benefit, approved_unallocated."""

    __tablename__ = "commitment_entries"

    id: Mapped[UUID] = pk()
    commitment_id: Mapped[UUID] = fk("cost_commitments.id")
    kind: Mapped[str] = mapped_column(String(30))
    amount: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[str] = mapped_column(Text)
    actor_id: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class VendorPayment(Base):
    """Append-only record of someone paying a vendor outside GolfTrip Connect (what an organizer fronted)."""

    __tablename__ = "vendor_payments"

    id: Mapped[UUID] = pk()
    commitment_id: Mapped[UUID] = fk("cost_commitments.id")
    paid_by: Mapped[UUID] = fk("users.id")
    amount: Mapped[Decimal] = mapped_column(Money)
    paid_on: Mapped[date]
    reference: Mapped[str | None] = mapped_column(String(200))
    corrects_id: Mapped[UUID | None] = mapped_column(ForeignKey("vendor_payments.id"), unique=True)
    actor_id: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class ParticipantObligation(Base):
    __tablename__ = "participant_obligations"
    __table_args__ = (UniqueConstraint("commitment_id", "participant_id", "component"),)

    id: Mapped[UUID] = pk()
    trip_id: Mapped[UUID] = fk("trips.id")
    commitment_id: Mapped[UUID] = fk("cost_commitments.id")
    participant_id: Mapped[UUID] = fk("trip_participants.id")
    component: Mapped[str] = mapped_column(String(10))  # deposit or balance
    explanation: Mapped[str] = mapped_column(String(400))
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = created()


class ObligationEntry(Base):
    """Append-only ledger. What a golfer owes is the sum of their entries."""

    __tablename__ = "obligation_entries"

    id: Mapped[UUID] = pk()
    obligation_id: Mapped[UUID] = fk("participant_obligations.id")
    kind: Mapped[str] = mapped_column(String(30))
    amount: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[str] = mapped_column(Text)
    reference: Mapped[str | None] = mapped_column(String(200))
    actor_id: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class ObligationTransition(Base):
    __tablename__ = "obligation_transitions"

    id: Mapped[UUID] = pk()
    obligation_id: Mapped[UUID] = fk("participant_obligations.id")
    from_status: Mapped[str | None] = mapped_column(String(20))
    to_status: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[UUID | None] = fk("users.id")  # empty means the scheduled worker
    reason: Mapped[str] = mapped_column(Text)
    evidence_ref: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = created()


class ObligationExemption(Base):
    __tablename__ = "obligation_exemptions"

    participant_id: Mapped[UUID] = mapped_column(ForeignKey("trip_participants.id"), primary_key=True)
    reason: Mapped[str] = mapped_column(Text)
    approved_by: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


class PaymentRecord(Base):
    __tablename__ = "payment_records"
    __table_args__ = (
        UniqueConstraint("submitted_by", "idempotency_key"),
        CheckConstraint("status IN ('submitted','confirmed','rejected','disputed')", name="ck_payment_status"),
    )

    id: Mapped[UUID] = pk()
    trip_id: Mapped[UUID] = fk("trips.id")
    payer_id: Mapped[UUID] = fk("trip_participants.id")
    recipient_user_id: Mapped[UUID | None] = fk("users.id")
    recipient_name: Mapped[str] = mapped_column(String(200))
    amount: Mapped[Decimal] = mapped_column(Money)  # negative on a correcting record
    currency: Mapped[str] = mapped_column(String(3))
    paid_on: Mapped[date]
    method_label: Mapped[str] = mapped_column(String(60))
    reference: Mapped[str | None] = mapped_column(String(200))
    evidence_cipher: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20))
    decided_by: Mapped[UUID | None] = fk("users.id")
    decision_reason: Mapped[str | None] = mapped_column(Text)
    corrects_id: Mapped[UUID | None] = mapped_column(ForeignKey("payment_records.id"), unique=True)
    submitted_by: Mapped[UUID] = fk("users.id")
    idempotency_key: Mapped[UUID]
    created_at: Mapped[datetime] = created()


class PaymentAllocation(Base):
    __tablename__ = "payment_allocations"

    id: Mapped[UUID] = pk()
    payment_id: Mapped[UUID] = fk("payment_records.id")
    obligation_id: Mapped[UUID] = fk("participant_obligations.id")
    amount: Mapped[Decimal] = mapped_column(Money)


class ResolutionTask(Base):
    """A payment dispute: both statements are kept until someone authorized settles it."""

    __tablename__ = "resolution_tasks"

    id: Mapped[UUID] = pk()
    trip_id: Mapped[UUID] = fk("trips.id")
    payment_id: Mapped[UUID] = fk("payment_records.id")
    assertions: Mapped[list] = mapped_column(JSONB)
    outcome: Mapped[str | None] = mapped_column(String(20))
    resolution: Mapped[str | None] = mapped_column(Text)
    resolved_by: Mapped[UUID | None] = fk("users.id")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created()


class FinancialReconciliation(Base):
    __tablename__ = "financial_reconciliations"

    id: Mapped[UUID] = pk()
    trip_id: Mapped[UUID] = fk("trips.id")
    closed: Mapped[bool]
    figures: Mapped[dict] = mapped_column(JSONB)
    actor_id: Mapped[UUID] = fk("users.id")
    created_at: Mapped[datetime] = created()


APPEND_ONLY = (
    "commitment_entries", "vendor_payments", "obligation_entries", "obligation_transitions",
    "payment_allocations", "financial_reconciliations",
)
