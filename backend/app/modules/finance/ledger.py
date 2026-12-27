"""Reads the append-only finance tables and derives every balance from them.

Nothing here stores a balance: owed, paid and exposed amounts are always recomputed.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.api import conflict, utc_now
from app.modules.finance.allocation import DUE_SOON_DAYS, ZERO, derive_status
from app.modules.finance.models import (
    CommitmentEntry, ObligationEntry, ObligationTransition, ParticipantObligation, PaymentAllocation,
    PaymentRecord, TripCostCommitment, TripFinance, VendorPayment,
)

CHARGES = {"allocation", "reallocation"}
FUNDING = ("organizer_funded", "sponsorship", "benefit", "approved_unallocated")


def today() -> date:
    return utc_now().date()


def latest_today() -> date:
    """The latest calendar date that is already "today" somewhere (UTC+14). A golfer ahead of
    UTC who records a payment made today must not be told the date is in the future."""
    return (utc_now() + timedelta(hours=14)).date()


@dataclass
class Facts:
    obligation: ParticipantObligation
    commitment: TripCostCommitment
    charged: Decimal = ZERO      # allocation and approved reallocations
    adjusted: Decimal = ZERO     # waivers, credits, subsidies (negative)
    transferred: Decimal = ZERO  # credit moved in (negative) or out (positive), already part of adjusted
    refunded: Decimal = ZERO
    paid: Decimal = ZERO         # confirmed only; submitted payments never count (FIN-010)
    pending: Decimal = ZERO
    held: Decimal = ZERO         # inside an open dispute: neither paid nor free to pay again
    disputed: bool = False
    on_hold: bool = False        # booking cancelled, new split not yet approved: nothing is collectable

    @property
    def past_due(self) -> bool:
        """Owed and late, whatever label it carries. A dispute never hides a debt (FIN-010)."""
        return bool(self.balance > 0 and self.due_date and self.due_date < today() and not self.on_hold
                    and self.commitment.status != "estimated")

    @property
    def payable(self) -> Decimal:
        return ZERO if self.on_hold else max(self.balance - self.pending - self.held, ZERO)

    @property
    def net(self) -> Decimal:
        return self.charged + self.adjusted

    @property
    def balance(self) -> Decimal:
        return self.net - self.paid + self.refunded

    @property
    def due_date(self) -> date | None:
        c = self.commitment
        return c.deposit_due if self.obligation.component == "deposit" else c.balance_due

    @property
    def status(self) -> str:
        status = derive_status(net=self.net, paid=self.paid, refunded=self.refunded, due_date=self.due_date,
                               today=today(), committed=self.commitment.status != "estimated" and not self.on_hold,
                               disputed=self.disputed)
        if status == "waived" and self.transferred < 0:
            return "paid"
        return "confirmed" if self.on_hold and status == "estimated" else status


def load_facts(db: Session, *where) -> list[Facts]:
    rows = db.execute(
        select(ParticipantObligation, TripCostCommitment)
        .join(TripCostCommitment, TripCostCommitment.id == ParticipantObligation.commitment_id)
        .where(*where).order_by(TripCostCommitment.created_at, TripCostCommitment.id,
                                ParticipantObligation.component.desc(), ParticipantObligation.id))
    facts = {o.id: Facts(o, c) for o, c in rows}
    if not facts:
        return []
    for oid, kind, total in db.execute(
            select(ObligationEntry.obligation_id, ObligationEntry.kind, func.sum(ObligationEntry.amount))
            .where(ObligationEntry.obligation_id.in_(facts)).group_by(ObligationEntry.obligation_id, ObligationEntry.kind)):
        if kind in CHARGES:
            facts[oid].charged += total
        elif kind == "refund":
            facts[oid].refunded += total
        else:
            facts[oid].adjusted += total
            if kind == "credit_transfer":
                facts[oid].transferred += total
    for oid, status, total in db.execute(
            select(PaymentAllocation.obligation_id, PaymentRecord.status, func.sum(PaymentAllocation.amount))
            .join(PaymentRecord, PaymentRecord.id == PaymentAllocation.payment_id)
            .where(PaymentAllocation.obligation_id.in_(facts))
            .group_by(PaymentAllocation.obligation_id, PaymentRecord.status)):
        if status == "confirmed":
            facts[oid].paid += total
        elif status == "submitted":
            facts[oid].pending += total
        elif status == "disputed":
            facts[oid].disputed = True
            facts[oid].held += total
    for cid in _awaiting_split(db, {f.commitment.id: f.commitment for f in facts.values()}):
        for f in facts.values():
            if f.commitment.id == cid:
                f.on_hold = True
    return list(facts.values())


def _awaiting_split(db: Session, commitments: dict[UUID, TripCostCommitment]) -> list[UUID]:
    """Cancelled bookings whose golfers are still charged something other than what the vendor keeps."""
    cancelled = {cid: c for cid, c in commitments.items() if c.status == "cancelled"}
    if not cancelled:
        return []
    keeps = {cid: c.amount for cid, c in cancelled.items()}
    for cid, kind, total in db.execute(
            select(CommitmentEntry.commitment_id, CommitmentEntry.kind, func.sum(CommitmentEntry.amount))
            .where(CommitmentEntry.commitment_id.in_(cancelled)).group_by(CommitmentEntry.commitment_id, CommitmentEntry.kind)):
        keeps[cid] += total if kind == "cost" else -total if kind in FUNDING else ZERO
    charged = dict(db.execute(
        select(ParticipantObligation.commitment_id, func.sum(ObligationEntry.amount))
        .join(ObligationEntry, ObligationEntry.obligation_id == ParticipantObligation.id)
        .where(ParticipantObligation.commitment_id.in_(cancelled), ObligationEntry.kind.in_(CHARGES))
        .group_by(ParticipantObligation.commitment_id)).all())
    return [cid for cid in cancelled if charged.get(cid, ZERO) != keeps[cid]]


def refresh_statuses(db: Session, facts: list[Facts], actor_id: UUID | None, reason: str,
                     evidence_ref: str | None = None) -> list[Facts]:
    """Record a transition for every obligation whose derived status moved (FIN-011)."""
    moved = []
    for f in facts:
        new, old = f.status, f.obligation.status
        if new != old:
            db.add(ObligationTransition(obligation_id=f.obligation.id, from_status=old or None, to_status=new,
                                        actor_id=actor_id, reason=reason, evidence_ref=evidence_ref))
            f.obligation.status = new
            moved.append(f)
    db.flush()
    return moved


def lock_finance(db: Session, trip_id: UUID) -> TripFinance:
    """Serialises finance changes per trip and refuses them once the books are closed."""
    db.execute(insert(TripFinance).values(trip_id=trip_id, tolerance=Decimal("1.00")).on_conflict_do_nothing())
    row = db.scalar(select(TripFinance).where(TripFinance.trip_id == trip_id).with_for_update()
                    .execution_options(populate_existing=True))
    if row.closed_at:
        raise conflict("This trip's finances are closed")
    return row


@dataclass
class Booking:
    commitment: TripCostCommitment
    cost: Decimal
    funding: dict[str, Decimal]
    vendor_payments: list[VendorPayment]
    facts: list[Facts] = field(default_factory=list)

    @property
    def to_allocate(self) -> Decimal:
        return self.cost - sum(self.funding.values(), ZERO)

    @property
    def allocated(self) -> Decimal:
        return sum((f.charged for f in self.facts), ZERO)

    @property
    def unallocated(self) -> Decimal:
        return self.to_allocate - self.allocated

    @property
    def collected(self) -> Decimal:
        return sum((f.paid - f.refunded for f in self.facts), ZERO)

    @property
    def vendor_paid(self) -> Decimal:
        return sum((v.amount for v in self.vendor_payments), ZERO)

    @property
    def exposed(self) -> Decimal:
        """What the organizer is still on the hook for: cost not funded and not collected."""
        # One golfer's overpayment is owed back to them; it does not cover what another has not paid.
        covered = sum((min(f.paid - f.refunded, max(f.net, ZERO)) for f in self.facts), ZERO)
        return ZERO if self.commitment.status == "estimated" else max(self.to_allocate - covered, ZERO)

    @property
    def fronted(self) -> Decimal:
        return max(self.vendor_paid - self.collected, ZERO)

    @property
    def unpaid_deposits(self) -> Decimal:
        return sum((max(f.balance, ZERO) for f in self.facts if f.obligation.component == "deposit"), ZERO)

    @property
    def risk(self) -> str | None:
        """Plain-language inventory risk (FIN-004)."""
        c, now = self.commitment, today()
        if c.status != "committed":
            return None
        unsplit = not self.facts and c.deposit_amount > self.vendor_paid
        if c.deposit_due and unsplit and (c.deposit_due - now).days <= DUE_SOON_DAYS:
            when = "was" if c.deposit_due < now else "is"
            return f"The cost is not split yet and the booking deposit {when} due {c.deposit_due.isoformat()}"
        if c.deposit_due and self.unpaid_deposits > 0 and (c.deposit_due - now).days <= DUE_SOON_DAYS:
            when = "was" if c.deposit_due < now else "is"
            return f"Deposits still unpaid; the booking deposit {when} due {c.deposit_due.isoformat()}"
        if c.nonrefundable_after and self.exposed > 0 and (c.nonrefundable_after - now).days <= DUE_SOON_DAYS:
            when = "became" if c.nonrefundable_after < now else "becomes"
            return f"Not fully collected; the booking {when} non-refundable on {c.nonrefundable_after.isoformat()}"
        return None


def load_bookings(db: Session, trip_id: UUID) -> list[Booking]:
    commitments = db.scalars(select(TripCostCommitment).where(TripCostCommitment.trip_id == trip_id)
                             .order_by(TripCostCommitment.created_at, TripCostCommitment.id)).all()
    ids = [c.id for c in commitments]
    entries: dict = defaultdict(lambda: defaultdict(lambda: ZERO))
    for cid, kind, total in db.execute(
            select(CommitmentEntry.commitment_id, CommitmentEntry.kind, func.sum(CommitmentEntry.amount))
            .where(CommitmentEntry.commitment_id.in_(ids)).group_by(CommitmentEntry.commitment_id, CommitmentEntry.kind)):
        entries[cid][kind] = total
    vendor = defaultdict(list)
    for payment in db.scalars(select(VendorPayment).where(VendorPayment.commitment_id.in_(ids))
                              .order_by(VendorPayment.created_at)):
        vendor[payment.commitment_id].append(payment)
    facts = defaultdict(list)
    for f in load_facts(db, ParticipantObligation.trip_id == trip_id):
        facts[f.commitment.id].append(f)
    return [Booking(c, c.amount + entries[c.id]["cost"], {k: entries[c.id][k] for k in FUNDING}, vendor[c.id], facts[c.id])
            for c in commitments]
