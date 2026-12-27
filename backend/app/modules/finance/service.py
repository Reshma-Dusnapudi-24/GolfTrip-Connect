import csv
import hashlib
import io
import json
from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.trips.people import lock_trip, same_text
from app.core.api import conflict, denied, invalid, utc_now
from app.modules.audit import service as audit
from app.modules.audit.models import AuditEvent
from app.modules.authorization.permissions import Permission as P
from app.modules.finance import allocation as alloc
from app.modules.finance.allocation import ZERO
from app.modules.finance.ledger import (
    Booking, Facts, latest_today, load_bookings, load_facts, lock_finance, refresh_statuses, today,
)
from app.modules.finance.models import (
    CommitmentEntry, FinancialReconciliation, ObligationEntry, ObligationExemption, ObligationTransition,
    ParticipantObligation, PaymentRecord, ResolutionTask, TripCostCommitment, TripFinance, VendorPayment,
)
from app.modules.finance.schemas import (
    CreditTransferIn, DueDatesIn,
    AdjustmentIn, AllocateIn, CommitmentEntryIn, CommitmentIn, ExemptionIn, VendorPaymentIn,
)
from app.modules.identity.models import User
from app.modules.notifications.service import notify
from app.modules.planning.service import nights_by_participant, room_types, rounds_by_participant
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import Trip, TripParticipant
from app.modules.trips.people import active_people, can, display_name, names_by_participant, participant_of

NOTICE = "GolfTrip Connect does not hold, move or process trip money. Pay the recipient directly, then record it here."
CONSEQUENCE = "Unpaid shares leave the organizer covering the booking and can put it at risk."


def usd(value: Decimal) -> str:
    return f"-${-value:,.2f}" if value < 0 else f"${value:,.2f}"


def _change(db: Session, trip_id: UUID, user_id: UUID, permission: P) -> tuple[Trip, TripParticipant, TripFinance]:
    trip, me = require_trip_permission(db, user_id, trip_id, permission)
    finance = lock_finance(db, trip_id)
    if trip.status == "closed":
        raise conflict("This trip is closed")
    return trip, me, finance


def _commitment(db: Session, commitment_id: UUID, user_id: UUID, permission: P) -> tuple[TripCostCommitment, Trip]:
    commitment = db.get(TripCostCommitment, commitment_id)
    if commitment is None:
        raise denied()
    trip, _, _ = _change(db, commitment.trip_id, user_id, permission)
    db.refresh(commitment)
    return commitment, trip


def _booking(db: Session, commitment: TripCostCommitment) -> Booking:
    db.flush()
    return next(b for b in load_bookings(db, commitment.trip_id) if b.commitment.id == commitment.id)


def golfers(db: Session, trip_id: UUID) -> list[tuple[TripParticipant, User]]:
    """Confirmed players: everyone who must have an obligation or a recorded exemption (FIN-002)."""
    return [(p, u) for p, u in active_people(db, trip_id)
            if can(p, P.FINANCE_VIEW_OWN) and p.rsvp_status == "confirmed"]


def _exempt(db: Session, trip_id: UUID) -> dict[UUID, ObligationExemption]:
    rows = db.scalars(select(ObligationExemption).join(
        TripParticipant, TripParticipant.id == ObligationExemption.participant_id)
        .where(TripParticipant.trip_id == trip_id))
    return {e.participant_id: e for e in rows}


# ---------------------------------------------------------------- commitments

def create_commitment(db: Session, trip_id: UUID, data: CommitmentIn, user_id: UUID) -> UUID:
    trip, _, _ = _change(db, trip_id, user_id, P.FINANCE_MANAGE_COSTS)
    if trip.status == "cancelled":
        raise conflict("This trip was cancelled")
    if data.currency != "USD" or trip.currency != "USD":
        raise invalid("Only US dollars are supported for trip costs")
    people = {u.id for p, u in active_people(db, trip_id) if can(p, P.FINANCE_VIEW_OWN)}
    responsible = data.responsible_user_id or user_id
    if not {responsible, data.recipient_user_id or responsible} <= people:
        raise invalid("The responsible person and recipient must be on this trip")
    lock_trip(db, trip_id)
    if db.scalar(select(TripCostCommitment.id).where(
            TripCostCommitment.trip_id == trip_id, TripCostCommitment.status != "cancelled",
            same_text(TripCostCommitment.vendor, data.vendor), same_text(TripCostCommitment.description, data.description),
            TripCostCommitment.category == data.category, TripCostCommitment.amount == data.amount,
            TripCostCommitment.balance_due.is_not_distinct_from(data.balance_due)).limit(1)):
        raise conflict("This cost is already recorded. If it is a separate charge, say so in the description.")
    values = data.model_dump() | {"responsible_user_id": responsible}
    commitment = TripCostCommitment(trip_id=trip_id, created_by=user_id, **values)
    db.add(commitment)
    db.flush()
    audit.record(db, user_id, "commitment.created", "commitment", commitment.id, trip_id=trip_id,
                 data=data.model_dump(mode="json"))
    db.commit()
    return commitment.id


def add_commitment_entry(db: Session, commitment_id: UUID, data: CommitmentEntryIn, user_id: UUID) -> None:
    """Change the cost, or say how part of it is funded. Obligations are never touched here."""
    permission = P.FINANCE_MANAGE_COSTS if data.kind == "cost" else P.FINANCE_MANAGE_ADJUSTMENTS
    commitment, trip = _commitment(db, commitment_id, user_id, permission)
    if _earlier(db, trip.id, data.request_id):
        return
    if data.amount == 0:
        raise invalid("The amount cannot be zero")
    db.add(CommitmentEntry(commitment_id=commitment.id, actor_id=user_id, **data.model_dump(exclude={"request_id"})))
    booking = _booking(db, commitment)
    if booking.cost < 0 or booking.to_allocate < 0 or booking.funding.get(data.kind, ZERO) < 0:
        raise invalid("That would take the cost or its funding below zero")
    audit.record(db, user_id, f"commitment.{data.kind}", "commitment", commitment.id, trip_id=trip.id,
                 reason=data.reason, data={"amount": data.amount, "request_id": data.request_id})
    db.commit()


def confirm_commitment(db: Session, commitment_id: UUID, user_id: UUID) -> None:
    commitment, trip = _commitment(db, commitment_id, user_id, P.FINANCE_MANAGE_COSTS)
    if commitment.status != "estimated":
        raise conflict("Only an estimate can be confirmed")
    _require_due_dates(commitment)
    commitment.status = "committed"
    db.flush()
    refresh_statuses(db, load_facts(db, ParticipantObligation.commitment_id == commitment.id), user_id,
                     "Booking confirmed with the vendor")
    audit.record(db, user_id, "commitment.confirmed", "commitment", commitment.id, trip_id=trip.id)
    db.commit()


def _require_due_dates(commitment: TripCostCommitment) -> None:
    if commitment.deposit_amount and not commitment.deposit_due:
        raise conflict("Set the date the deposit is due before marking this booked")
    if commitment.deposit_amount < commitment.amount and not commitment.balance_due:
        raise conflict("Set the date the balance is due before marking this booked")


def set_due_dates(db: Session, commitment_id: UUID, data: DueDatesIn, user_id: UUID) -> None:
    """Adds or corrects when money is due, including for costs saved before a date was required."""
    commitment, trip = _commitment(db, commitment_id, user_id, P.FINANCE_MANAGE_COSTS)
    if commitment.status == "cancelled":
        raise conflict("This cost was cancelled")
    before = {"deposit_due": commitment.deposit_due, "balance_due": commitment.balance_due}
    commitment.deposit_due = data.deposit_due or commitment.deposit_due
    commitment.balance_due = data.balance_due or commitment.balance_due
    if commitment.deposit_due and commitment.balance_due and commitment.balance_due < commitment.deposit_due:
        raise invalid("The balance cannot be due before the deposit")
    db.flush()
    refresh_statuses(db, load_facts(db, ParticipantObligation.commitment_id == commitment.id), user_id, data.reason)
    audit.record(db, user_id, "commitment.due_dates_set", "commitment", commitment.id, trip_id=trip.id, reason=data.reason,
                 data={"from": before, "to": {"deposit_due": commitment.deposit_due, "balance_due": commitment.balance_due}})
    db.commit()


def transfer_credit(db: Session, obligation_id: UUID, data: CreditTransferIn, user_id: UUID) -> None:
    """Moves money a golfer has overpaid on one part to another they still owe. Only on explicit approval, and only
    between amounts owed to the same recipient: the app records it, it does not move money."""
    source = db.get(ParticipantObligation, obligation_id)
    if source is None:
        raise denied()
    trip, _, _ = _change(db, source.trip_id, user_id, P.FINANCE_MANAGE_ADJUSTMENTS)
    if _earlier(db, trip.id, data.request_id):
        return
    facts = {f.obligation.id: f for f in load_facts(
        db, ParticipantObligation.participant_id == source.participant_id, ParticipantObligation.trip_id == trip.id)}
    have, want = facts[obligation_id], facts.get(data.target_obligation_id)
    if want is None or want is have:
        raise invalid("Choose another amount this golfer owes")
    if _recipient(db, have.commitment) != _recipient(db, want.commitment):
        raise invalid("Those amounts are paid to different people, so credit cannot move between them")
    if data.amount > max(-have.balance, ZERO):
        raise invalid(f"Only {usd(max(-have.balance, ZERO))} is in credit")
    if data.amount > want.payable:
        raise invalid(f"Only {usd(want.payable)} is outstanding there")
    for fact, amount, note in ((have, data.amount, f"moved to {want.commitment.description} ({want.obligation.component})"),
                               (want, -data.amount, f"moved from {have.commitment.description} ({have.obligation.component})")):
        db.add(ObligationEntry(obligation_id=fact.obligation.id, kind="credit_transfer", amount=amount, actor_id=user_id,
                               reason=f"Credit {note}. {data.reason}"))
    db.flush()
    refresh_statuses(db, load_facts(db, ParticipantObligation.id.in_((have.obligation.id, want.obligation.id))),
                     user_id, data.reason)
    audit.record(db, user_id, "obligation.credit_transferred", "obligation", have.obligation.id, trip_id=trip.id,
                 reason=data.reason, data={"to": want.obligation.id, "amount": data.amount, "request_id": data.request_id})
    payer = db.get(TripParticipant, source.participant_id)
    notify(db, [payer.user_id], "payment", f"{usd(data.amount)} of your credit was applied",
           f"From {have.commitment.description} to {want.commitment.description}. {data.reason}",
           trip_id=trip.id, link=f"/trips/{trip.id}/money")
    db.commit()


def cancel_commitment(db: Session, commitment_id: UUID, retained: Decimal, reason: str, user_id: UUID) -> None:
    """The booking is off. What the vendor keeps stays as the cost, to be re-allocated on approval."""
    commitment, trip = _commitment(db, commitment_id, user_id, P.FINANCE_MANAGE_COSTS)
    booking = _booking(db, commitment)
    if commitment.status == "cancelled":
        raise conflict("Already cancelled")
    if retained > booking.cost:
        raise invalid("The vendor cannot keep more than the cost")
    if booking.to_allocate - (booking.cost - retained) < 0:
        raise invalid("Reduce the recorded funding first; it is more than what the vendor keeps")
    if retained != booking.cost:
        db.add(CommitmentEntry(commitment_id=commitment.id, kind="cost", amount=retained - booking.cost,
                               reason=reason, actor_id=user_id))
    commitment.status = "cancelled"
    db.flush()
    refresh_statuses(db, load_facts(db, ParticipantObligation.commitment_id == commitment.id), user_id, reason)
    audit.record(db, user_id, "commitment.cancelled", "commitment", commitment.id, trip_id=trip.id,
                 reason=reason, data={"retained": retained})
    db.commit()


def record_vendor_payment(db: Session, commitment_id: UUID, data: VendorPaymentIn, user_id: UUID) -> UUID:
    commitment, trip = _commitment(db, commitment_id, user_id, P.FINANCE_MANAGE_COSTS)
    if done := _earlier(db, trip.id, data.request_id):
        return UUID(done)
    if data.paid_on > latest_today():
        raise invalid("The payment date cannot be in the future")
    payer = data.paid_by or user_id
    if payer not in {u.id for _, u in active_people(db, trip.id)}:
        raise invalid("The payer must be on this trip")
    booking = _booking(db, commitment)
    if booking.vendor_paid + data.amount > booking.cost:
        raise invalid(f"That is more than the {usd(booking.cost - booking.vendor_paid)} still owed to the vendor")
    payment = VendorPayment(commitment_id=commitment.id, actor_id=user_id, **(data.model_dump(exclude={"request_id"}) | {"paid_by": payer}))
    db.add(payment)
    db.flush()
    audit.record(db, user_id, "vendor_payment.recorded", "vendor_payment", payment.id, trip_id=trip.id,
                 data=data.model_dump(mode="json"))
    db.commit()
    return payment.id


def reverse_vendor_payment(db: Session, payment_id: UUID, reason: str, user_id: UUID) -> None:
    original = db.get(VendorPayment, payment_id)
    if original is None:
        raise denied()
    commitment, trip = _commitment(db, original.commitment_id, user_id, P.FINANCE_MANAGE_COSTS)
    if original.corrects_id or db.scalar(select(VendorPayment.id).where(VendorPayment.corrects_id == original.id)):
        raise conflict("This payment was already corrected")
    db.add(VendorPayment(commitment_id=commitment.id, paid_by=original.paid_by, amount=-original.amount,
                         paid_on=today(), reference=original.reference, corrects_id=original.id, actor_id=user_id))
    audit.record(db, user_id, "vendor_payment.reversed", "vendor_payment", original.id, trip_id=trip.id, reason=reason)
    db.commit()


# ---------------------------------------------------------------- allocation

EXPLAIN = {
    "equal": "Equal split", "selected": "Equal split between selected golfers", "exact": "Exact amounts",
    "percentage": "Split by percentage", "shares": "Split by shares", "room_type": "Split by room type",
    "nights": "Split by nights stayed", "rounds": "Split by rounds played",
}


def _planned_values(db: Session, trip: Trip, spec: dict, people: list[str]) -> dict[str, Decimal]:
    if spec["values"] is not None:
        return {k: Decimal(v) for k, v in spec["values"].items()}
    if spec["method"] == "room_type":
        types = room_types(db, trip.id)
        unweighted = {types[p] for p in people if p in types} - set(spec["room_weights"])
        if unweighted:
            raise alloc.AllocationError(f"Set a weight for room type: {', '.join(sorted(unweighted))}")
        return {p: Decimal(spec["room_weights"][t]) for p, t in types.items() if t in spec["room_weights"]}
    if spec["method"] == "nights":
        return nights_by_participant(db, trip)
    if spec["method"] == "rounds":
        return rounds_by_participant(db, trip.id, people)
    return {}


def _shares(db: Session, trip: Trip, booking: Booking, spec: dict, people: list[str]) -> dict[str, tuple]:
    """Each golfer's (deposit, balance) under spec, or a plain-language allocation error."""
    values = _planned_values(db, trip, spec, people)
    totals = alloc.allocate(spec["method"], booking.to_allocate, people, values)
    return alloc.split_deposit(totals, booking.commitment.deposit_amount)


def _paying(db: Session, trip_id: UUID) -> list[str]:
    """Confirmed golfers without an exemption."""
    exempt = {str(p) for p in _exempt(db, trip_id)}
    return [str(p.id) for p, _ in golfers(db, trip_id) if str(p.id) not in exempt]


def _targets(db: Session, trip_id: UUID, spec: dict, confirmed: list[str] | None = None) -> list[str]:
    confirmed = _paying(db, trip_id) if confirmed is None else confirmed
    if spec["participant_ids"] is None:
        return confirmed
    return [p for p in spec["participant_ids"] if p in confirmed]


def _effect(booking: Booking, shares: dict[str, tuple], names: dict[UUID, str]) -> dict:
    old: dict = defaultdict(lambda: ZERO)
    settled: dict = defaultdict(lambda: ZERO)
    for f in booking.facts:
        key = str(f.obligation.participant_id)
        old[key] += f.charged
        settled[key] += f.paid - f.refunded - f.adjusted
    rows = []
    for pid in sorted({*old, *shares}, key=lambda p: (names.get(UUID(p), ""), p)):
        new = sum(shares.get(pid, (ZERO, ZERO)), ZERO)
        rows.append({"participant_id": pid, "name": names.get(UUID(pid), "Golfer"), "before": old[pid],
                     "after": new, "change": new - old[pid], "balance_after": new - settled[pid],
                     "deposit": shares.get(pid, (ZERO, ZERO))[0]})
    fingerprint = json.dumps([str(booking.commitment.id), str(booking.to_allocate),
                              [[r["participant_id"], str(r["before"]), str(r["after"]), str(r["deposit"])] for r in rows]])
    return {"effect_id": hashlib.sha256(fingerprint.encode()).hexdigest()[:32], "rows": rows,
            "total": sum((r["after"] for r in rows), ZERO), "to_allocate": booking.to_allocate,
            "changes_existing": bool(booking.facts) and any(r["change"] for r in rows),
            # Approving again is explained even when no amount moves, so the form must ask.
            "needs_reason": bool(booking.facts)}


def allocate(db: Session, commitment_id: UUID, data: AllocateIn, user_id: UUID) -> dict:
    commitment, trip = _commitment(
        db, commitment_id, user_id, P.FINANCE_ALLOCATE if data.dry_run else P.FINANCE_APPROVE_ALLOCATION)
    spec = json.loads(data.model_dump_json(include={"method", "participant_ids", "values", "room_weights"}))
    if data.method == "selected" and not data.participant_ids:
        raise invalid("Choose which golfers share this cost")
    if data.method == "exact" and any(v != v.quantize(Decimal("0.01")) for v in (data.values or {}).values()):
        raise invalid("Exact amounts cannot be smaller than a cent")
    people = _targets(db, trip.id, spec)
    if data.participant_ids and len(people) != len(set(data.participant_ids)):
        raise invalid("Every selected golfer must be confirmed on this trip and not exempt")
    booking = _booking(db, commitment)
    try:
        shares = _shares(db, trip, booking, spec, people)
    except alloc.AllocationError as exc:
        raise invalid(str(exc)) from exc
    effect = _effect(booking, shares, names_by_participant(db, trip.id)) | {"applied": False}
    if data.dry_run:
        db.rollback()  # releases the lock; a preview changes nothing
        return effect
    if booking.facts and data.effect_id != effect["effect_id"]:
        raise conflict("Golfers already owe a share of this booking. Preview the change and approve that exact preview.")
    if booking.facts and not data.reason:
        raise invalid("Give a reason for changing what golfers owe")
    _apply(db, trip, booking, shares, spec, data.reason or "Initial allocation", user_id)
    audit.record(db, user_id, "commitment.allocated", "commitment", commitment.id, trip_id=trip.id, reason=data.reason,
                 data={"method": data.method, "effect_id": effect["effect_id"], "total": effect["total"]})
    db.commit()
    return effect | {"applied": True}


def _apply(db: Session, trip: Trip, booking: Booking, shares: dict[str, tuple], spec: dict, reason: str,
           user_id: UUID) -> None:
    commitment = booking.commitment
    existing = {(str(f.obligation.participant_id), f.obligation.component): f for f in booking.facts}
    changed: dict[str, Decimal] = defaultdict(lambda: ZERO)
    how = f"{EXPLAIN[spec['method']]} of {usd(booking.to_allocate)} between {len(shares)} golfers"
    for pid in {*shares, *(p for p, _ in existing)}:
        for component, target in zip(("deposit", "balance"), shares.get(pid, (ZERO, ZERO)), strict=True):
            fact = existing.get((pid, component))
            if fact is None and target == 0:
                continue
            obligation = fact.obligation if fact else ParticipantObligation(
                trip_id=trip.id, commitment_id=commitment.id, participant_id=UUID(pid), component=component, status="")
            obligation.explanation = how if pid in shares else "No longer part of this cost"
            db.add(obligation)
            db.flush()
            delta = target - (fact.charged if fact else ZERO)
            if delta or fact is None:
                db.add(ObligationEntry(obligation_id=obligation.id, kind="reallocation" if fact else "allocation",
                                       amount=delta, reason=reason, actor_id=user_id))
                changed[pid] += delta
    commitment.allocation = spec
    db.flush()
    _reverse_stranded_credits(db, commitment.id, user_id)
    refresh_statuses(db, load_facts(db, ParticipantObligation.commitment_id == commitment.id), user_id, reason)
    users = {str(p.id): p.user_id for p in db.scalars(select(TripParticipant).where(TripParticipant.trip_id == trip.id))}
    for pid, delta in changed.items():
        if delta:
            total = sum(shares.get(pid, (ZERO, ZERO)), ZERO)
            notify(db, [users[pid]], "payment", f"Your share of {commitment.description} is {usd(total)}",
                   f"{how}. Reason: {reason}. {NOTICE}", trip_id=trip.id, link=f"/trips/{trip.id}/money")


def _reverse_stranded_credits(db: Session, commitment_id: UUID, user_id: UUID) -> None:
    """A credit can never exceed the share it reduces: otherwise a golfer is "owed" money they never paid."""
    for f in load_facts(db, ParticipantObligation.commitment_id == commitment_id):
        if f.net >= 0:
            continue
        kind = db.scalar(select(ObligationEntry.kind).where(
            ObligationEntry.obligation_id == f.obligation.id, ObligationEntry.kind.notin_(("allocation", "reallocation", "refund")))
            .order_by(ObligationEntry.created_at.desc()).limit(1))
        db.add(ObligationEntry(obligation_id=f.obligation.id, kind=kind, amount=-f.net, actor_id=user_id,
                               reason="Credit reversed: the share fell below it"))
    db.flush()


def pending_changes(db: Session, trip_id: UUID, user_id: UUID, remove: list[UUID] = (), add: list[UUID] = (),
                    bookings: list[Booking] | None = None) -> list[dict]:
    """What obligations would become if every allocation were redone for the current (or proposed)
    roster, rooms and rounds. Nothing changes until someone approves each one (FIN-012)."""
    trip, _ = require_trip_permission(db, user_id, trip_id, P.FINANCE_VIEW_ALL)
    names = names_by_participant(db, trip_id)
    for pid in add:
        participant_of(db, trip_id, pid)
    out, confirmed = [], _paying(db, trip_id)  # looked up once, not once per booking
    for booking in load_bookings(db, trip_id) if bookings is None else bookings:
        spec = booking.commitment.allocation
        if not spec:
            continue
        people = [p for p in _targets(db, trip_id, spec, confirmed) if UUID(p) not in remove]
        if spec["participant_ids"] is None:
            people += [str(p) for p in add if str(p) not in people]
        row = {"commitment_id": booking.commitment.id, "description": booking.commitment.description,
               "allocation": spec}
        try:
            effect = _effect(booking, _shares(db, trip, booking, spec, people), names)
        except alloc.AllocationError as exc:
            out.append(row | {"problem": f"{exc}. Choose a new allocation.", "rows": []})
            continue
        if effect["changes_existing"]:
            out.append(row | effect | {"problem": None})
    return out


def _earlier(db: Session, trip_id: UUID, request_id: UUID | None) -> str | None:
    """The record an identical request already made. The finance row lock keeps two from racing."""
    if request_id is None:
        return None
    return db.scalar(select(AuditEvent.object_id).where(
        AuditEvent.scope == f"trip:{trip_id}", AuditEvent.data["request_id"].astext == str(request_id)).limit(1))


def adjust(db: Session, obligation_id: UUID, data: AdjustmentIn, user_id: UUID) -> None:
    obligation = db.get(ParticipantObligation, obligation_id)
    if obligation is None:
        raise denied()
    trip, _, _ = _change(db, obligation.trip_id, user_id, P.FINANCE_MANAGE_ADJUSTMENTS)
    if _earlier(db, trip.id, data.request_id):
        return
    fact = load_facts(db, ParticipantObligation.id == obligation_id)[0]
    if data.kind == "refund":
        if data.amount > fact.paid - fact.refunded:
            raise invalid(f"Only {usd(fact.paid - fact.refunded)} was collected and not yet refunded")
        amount = data.amount
    else:
        if data.amount > fact.net:
            raise invalid(f"The golfer's share is only {usd(fact.net)}")
        amount = -data.amount
    db.add(ObligationEntry(obligation_id=obligation_id, kind=data.kind, amount=amount, reason=data.reason,
                           reference=data.reference, actor_id=user_id))
    db.flush()
    refresh_statuses(db, load_facts(db, ParticipantObligation.id == obligation_id), user_id, data.reason, data.reference)
    label = data.kind.replace("_", " ")
    audit.record(db, user_id, f"obligation.{data.kind}", "obligation", obligation_id, trip_id=trip.id,
                 reason=data.reason, data={"amount": data.amount, "request_id": data.request_id})
    payer = db.get(TripParticipant, obligation.participant_id)
    notify(db, [payer.user_id], "payment", f"A {label} of {usd(data.amount)} was recorded for you",
           f"{fact.commitment.description}: {data.reason}", trip_id=trip.id, link=f"/trips/{trip.id}/money")
    db.commit()


def set_exemption(db: Session, trip_id: UUID, data: ExemptionIn, user_id: UUID) -> None:
    _change(db, trip_id, user_id, P.FINANCE_MANAGE_ADJUSTMENTS)
    participant = participant_of(db, trip_id, data.participant_id)
    if db.get(ObligationExemption, participant.id):
        raise conflict("This golfer is already exempt")
    if any(f.net for f in load_facts(db, ParticipantObligation.participant_id == participant.id)):
        raise conflict("This golfer already owes a share. Record a waiver instead.")
    db.add(ObligationExemption(participant_id=participant.id, reason=data.reason, approved_by=user_id))
    audit.record(db, user_id, "exemption.granted", "participant", participant.id, trip_id=trip_id, reason=data.reason)
    db.commit()


def remove_exemption(db: Session, trip_id: UUID, participant_id: UUID, reason: str, user_id: UUID) -> None:
    _change(db, trip_id, user_id, P.FINANCE_MANAGE_ADJUSTMENTS)
    exemption = _exempt(db, trip_id).get(participant_id)
    if exemption is None:
        raise denied()
    db.delete(exemption)
    audit.record(db, user_id, "exemption.removed", "participant", participant_id, trip_id=trip_id, reason=reason)
    db.commit()


# ---------------------------------------------------------------- views

def _name(db: Session, user_id: UUID) -> str:
    user = db.get(User, user_id)
    # The session keeps records only while something refers to them. Holding this one avoids
    # reading the same person again for every row on a money page.
    db.info.setdefault("people", set()).add(user)
    return display_name(user)


def _recipient(db: Session, c: TripCostCommitment) -> str:
    return _name(db, c.recipient_user_id) if c.recipient_user_id else c.vendor


def _next_action(f: Facts, recipient: str) -> str:
    left = f.balance - f.pending
    if f.on_hold:
        return "Nothing for now: the booking was cancelled and the new split is not approved yet"
    if f.disputed:
        return "Waiting for a payment dispute to be settled"
    if f.balance < 0:
        return f"You are owed {usd(-f.balance)}"
    if f.balance == 0:
        return "Nothing to do"
    if f.commitment.status == "estimated":
        return "Nothing yet: this is an estimate"
    if left <= 0:
        return f"Waiting for {recipient} to confirm your payment"
    return f"Pay {recipient} {usd(left)}" + (f" by {f.due_date.isoformat()}" if f.due_date else "")


def present_obligation(db: Session, f: Facts) -> dict:
    recipient = _recipient(db, f.commitment)
    return {
        "id": f.obligation.id, "commitment_id": f.commitment.id, "description": f.commitment.description,
        "vendor": f.commitment.vendor, "category": f.commitment.category, "component": f.obligation.component,
        "explanation": f.obligation.explanation, "recipient": recipient, "due_date": f.due_date,
        "charged": f.charged, "adjusted": f.adjusted, "owed": f.net, "paid": f.paid, "refunded": f.refunded,
        "pending": f.pending, "balance": f.balance, "status": f.status,
        "cancellation_terms": f.commitment.cancellation_terms, "next_action": _next_action(f, recipient),
        "payable": f.payable, "on_hold": f.on_hold, "credit": max(-f.balance, ZERO),
    }


def _totals(facts: list[Facts]) -> dict:
    return {"owed": sum((f.net for f in facts), ZERO), "paid": sum((f.paid - f.refunded for f in facts), ZERO),
            "pending": sum((f.pending for f in facts), ZERO), "balance": sum((f.balance for f in facts), ZERO),
            "overdue": sum((f.balance for f in facts if f.past_due), ZERO)}


def my_finances(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    from app.modules.finance.payments import present_payments
    _, me = require_trip_permission(db, user_id, trip_id, P.FINANCE_VIEW_OWN)
    facts = load_facts(db, ParticipantObligation.participant_id == me.id)
    exemption = db.get(ObligationExemption, me.id)
    return {"notice": NOTICE, "currency": "USD", "totals": _totals(facts),
            "exemption": exemption.reason if exemption else None,
            "obligations": [present_obligation(db, f) for f in facts],
            "payments": present_payments(db, user_id, PaymentRecord.payer_id == me.id),
            "to_confirm": present_payments(db, user_id, PaymentRecord.trip_id == trip_id,
                                           PaymentRecord.recipient_user_id == user_id,
                                           PaymentRecord.status == "submitted")}


def present_booking(db: Session, b: Booking, names: dict[UUID, str] | None = None) -> dict:
    c = b.commitment
    names = names or names_by_participant(db, c.trip_id)
    late = sorted(names[f.obligation.participant_id] for f in b.facts
                  if f.obligation.component == "deposit" and f.balance > 0)
    return {
        "id": c.id, "vendor": c.vendor, "description": c.description, "category": c.category, "status": c.status,
        "cost": b.cost, "original_cost": c.amount, "funding": b.funding, "to_allocate": b.to_allocate,
        "allocated": b.allocated, "unallocated": b.unallocated, "collected": b.collected,
        "vendor_paid": b.vendor_paid, "vendor_owed": b.cost - b.vendor_paid, "exposed": b.exposed,
        "fronted": b.fronted, "unpaid_deposits": b.unpaid_deposits, "unpaid_deposit_by": late, "risk": b.risk,
        "deposit_amount": c.deposit_amount, "deposit_due": c.deposit_due, "balance_due": c.balance_due,
        "nonrefundable_after": c.nonrefundable_after, "cancellation_terms": c.cancellation_terms,
        "responsible": _name(db, c.responsible_user_id), "recipient": _recipient(db, c),
        "allocation": c.allocation,
        "vendor_payments": [{"id": v.id, "amount": v.amount, "paid_on": v.paid_on, "reference": v.reference,
                             "paid_by": _name(db, v.paid_by), "corrects_id": v.corrects_id}
                            for v in b.vendor_payments],
    }


def overview(db: Session, trip_id: UUID, user_id: UUID) -> dict:
    from app.modules.finance.payments import present_disputes, present_payments
    require_trip_permission(db, user_id, trip_id, P.FINANCE_VIEW_ALL)
    bookings = load_bookings(db, trip_id)
    facts = [f for b in bookings for f in b.facts]
    names, exempt = names_by_participant(db, trip_id), _exempt(db, trip_id)
    by_person: dict = defaultdict(list)
    for f in facts:
        by_person[f.obligation.participant_id].append(f)
    roster = {p.id for p, _ in golfers(db, trip_id)}
    people = [{"participant_id": pid, "name": names[pid], "confirmed": pid in roster,
               "exemption": exempt[pid].reason if pid in exempt else None,
               "missing": pid in roster and pid not in exempt and not by_person.get(pid),
               **_totals(by_person.get(pid, [])),
               "obligations": [present_obligation(db, f) for f in by_person.get(pid, [])]}
              for pid in sorted({*roster, *by_person, *exempt}, key=lambda p: (names[p], str(p)))]
    finance = db.get(TripFinance, trip_id)
    return {
        "notice": NOTICE, "currency": "USD",
        "tolerance": finance.tolerance if finance else Decimal("1.00"),
        "closed_at": finance.closed_at if finance else None,
        "totals": _totals(facts) | {
            "cost": sum((b.cost for b in bookings), ZERO), "exposed": sum((b.exposed for b in bookings), ZERO),
            "fronted": sum((b.fronted for b in bookings), ZERO),
            "organizer_funded": sum((b.funding["organizer_funded"] for b in bookings), ZERO),
            "unallocated": sum((b.unallocated for b in bookings), ZERO)},
        "commitments": [present_booking(db, b, names) for b in bookings],
        "people": people,
        "awaiting_confirmation": present_payments(db, user_id, PaymentRecord.trip_id == trip_id,
                                                  PaymentRecord.status == "submitted"),
        "disputes": present_disputes(db, trip_id),
        "confirmed_payments": present_payments(db, user_id, PaymentRecord.trip_id == trip_id, PaymentRecord.status == "confirmed"),
        "changes_to_review": len(pending_changes(db, trip_id, user_id, bookings=bookings)),
    }


def obligation_history(db: Session, obligation_id: UUID, user_id: UUID) -> dict:
    obligation = db.get(ParticipantObligation, obligation_id)
    if obligation is None:
        raise denied()
    _, me = require_trip_permission(db, user_id, obligation.trip_id, P.FINANCE_VIEW_OWN)
    if obligation.participant_id != me.id and not can(me, P.FINANCE_VIEW_ALL):
        raise denied()
    who = {u.id: display_name(u) for u in db.scalars(select(User).join(
        TripParticipant, TripParticipant.user_id == User.id).where(TripParticipant.trip_id == obligation.trip_id))}
    entries = db.scalars(select(ObligationEntry).where(ObligationEntry.obligation_id == obligation_id)
                         .order_by(ObligationEntry.created_at, ObligationEntry.id))
    moves = db.scalars(select(ObligationTransition).where(ObligationTransition.obligation_id == obligation_id)
                       .order_by(ObligationTransition.created_at, ObligationTransition.id))
    return {
        "obligation": present_obligation(db, load_facts(db, ParticipantObligation.id == obligation_id)[0]),
        "entries": [{"id": e.id, "kind": e.kind, "amount": e.amount, "reason": e.reason, "reference": e.reference,
                     "by": who.get(e.actor_id), "at": e.created_at} for e in entries],
        "transitions": [{"from": t.from_status, "to": t.to_status, "reason": t.reason, "evidence": t.evidence_ref,
                         "by": who.get(t.actor_id, "Scheduled check"), "at": t.created_at} for t in moves],
    }


# ---------------------------------------------------------------- reminders

def reminder_preview(db: Session, trip_id: UUID, user_id: UUID) -> list[dict]:
    """Only golfers with a due or overdue balance they have not already submitted a payment for."""
    require_trip_permission(db, user_id, trip_id, P.PAYMENT_SEND_REMINDER)
    names, grouped = names_by_participant(db, trip_id), defaultdict(list)
    for f in load_facts(db, ParticipantObligation.trip_id == trip_id):
        soon = f.due_date and (f.due_date - today()).days <= alloc.DUE_SOON_DAYS
        chase = f.past_due or f.status in ("due", "overdue") or f.status == "partially_paid" and soon
        if f.balance - f.pending > 0 and chase and not f.on_hold:
            grouped[f.obligation.participant_id].append(f)
    return [{"participant_id": pid, "name": names[pid], "amount": sum((f.balance - f.pending for f in items), ZERO),
             "due_date": min(f.due_date for f in items), "overdue": any(f.past_due for f in items),
             "overdue_amount": sum((f.balance - f.pending for f in items if f.past_due), ZERO),
             "items": [f"{f.commitment.description} ({f.obligation.component}) to {_recipient(db, f.commitment)}"
                       for f in items],
             "consequence": CONSEQUENCE}
            for pid, items in sorted(grouped.items(), key=lambda kv: names[kv[0]])]


def _reminder_title(row: dict) -> str:
    """Only the late part is called late."""
    when = row["due_date"].isoformat()
    if not row["overdue"]:
        return f"{usd(row['amount'])} is due {when}"
    later = row["amount"] - row["overdue_amount"]
    return f"{usd(row['overdue_amount'])} is overdue since {when}" + (f"; {usd(later)} more is due later" if later > 0 else "")


def send_reminders(db: Session, trip_id: UUID, participant_ids: list[UUID], user_id: UUID) -> int:
    rows = {r["participant_id"]: r for r in reminder_preview(db, trip_id, user_id)}
    if set(participant_ids) - set(rows):
        raise conflict("Someone in that list no longer has a payment due. Refresh the preview.")
    sent = 0
    for pid in dict.fromkeys(participant_ids):
        r, participant = rows[pid], db.get(TripParticipant, pid)
        sent += notify(
            db, [participant.user_id], "payment",
            _reminder_title(r),
            f"For: {'; '.join(r['items'])}. {r['consequence']} {NOTICE}",
            trip_id=trip_id, link=f"/trips/{trip_id}/money", dedupe=f"pay-remind:{trip_id}:{today()}")
    audit.record(db, user_id, "payment.reminded", "trip", trip_id, trip_id=trip_id,
                 data={"participants": participant_ids, "sent": sent})
    db.commit()
    return sent


def daily_status_check(db: Session) -> None:
    """Worker job: move obligations to due/overdue as dates pass, telling only the golfer concerned."""
    live = select(Trip.id).outerjoin(TripFinance, TripFinance.trip_id == Trip.id).where(
        TripFinance.closed_at.is_(None), Trip.is_active.is_(True), Trip.status.notin_(("closed", "cancelled")))
    facts = load_facts(db, ParticipantObligation.trip_id.in_(live), TripCostCommitment.status != "estimated")
    for f in refresh_statuses(db, facts, None, "Due date check"):
        if f.status not in ("due", "overdue") or f.balance - f.pending <= 0:
            continue
        payer = db.get(TripParticipant, f.obligation.participant_id)
        if payer.is_active:
            notify(db, [payer.user_id], "payment",
                   f"{usd(f.balance - f.pending)} for {f.commitment.description} is {f.status}",
                   f"Due {f.due_date.isoformat()} to {_recipient(db, f.commitment)}. {CONSEQUENCE} {NOTICE}",
                   trip_id=f.obligation.trip_id, link=f"/trips/{f.obligation.trip_id}/money",
                   dedupe=f"pay-{f.status}:{f.obligation.id}:{f.due_date}")


# ---------------------------------------------------------------- reconciliation and exports

def _figures(db: Session, trip_id: UUID, tolerance: Decimal) -> dict:
    bookings = load_bookings(db, trip_id)
    facts = [f for b in bookings for f in b.facts]
    names = names_by_participant(db, trip_id)
    items = []

    def item(amount: Decimal, text: str):
        if amount:
            items.append({"amount": amount, "text": text})

    for b in bookings:
        label = b.commitment.description
        item(b.unallocated, f"{label}: cost not allocated or funded")
        item(b.cost - b.vendor_paid, f"{label}: vendor cost without a recorded vendor payment")
    for f in facts:
        item(f.balance, f"{names[f.obligation.participant_id]}: {f.commitment.description} ({f.obligation.component}) "
                        + ("still owed" if f.balance > 0 else "owed back to the golfer"))

    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    blockers = []
    for n, text in (
        (count(PaymentRecord, PaymentRecord.trip_id == trip_id, PaymentRecord.status == "submitted"),
         "payment(s) waiting for confirmation"),
        (count(ResolutionTask, ResolutionTask.trip_id == trip_id, ResolutionTask.outcome.is_(None)),
         "payment dispute(s) open"),
        (sum(b.commitment.status == "estimated" for b in bookings), "booking(s) still only estimated"),
    ):
        if n:
            blockers.append(f"{n} {text}")
    exempt, covered = _exempt(db, trip_id), {f.obligation.participant_id for f in facts}
    if bookings:
        blockers += [f"{display_name(u)} has no obligation or exemption" for p, u in golfers(db, trip_id)
                     if p.id not in exempt and p.id not in covered]
    variance = sum((abs(i["amount"]) for i in items), ZERO)
    if variance > tolerance:
        blockers.append(f"{usd(variance)} is unexplained; the limit is {usd(tolerance)}")
    adjustments: dict = defaultdict(lambda: ZERO)
    for kind, total in db.execute(
            select(ObligationEntry.kind, func.sum(ObligationEntry.amount)).join(
                ParticipantObligation, ParticipantObligation.id == ObligationEntry.obligation_id)
            .where(ParticipantObligation.trip_id == trip_id, ObligationEntry.kind.not_in(("allocation", "reallocation")))
            .group_by(ObligationEntry.kind)):
        adjustments[kind] = total
    return {
        "currency": "USD", "tolerance": tolerance, "variance": variance, "items": items, "blockers": blockers,
        "can_close": not blockers, "cost": sum((b.cost for b in bookings), ZERO),
        "funding": {k: sum((b.funding[k] for b in bookings), ZERO) for k in (bookings[0].funding if bookings else {})},
        "obligations": sum((f.charged for f in facts), ZERO), "adjustments": dict(adjustments),
        "payments_confirmed": sum((f.paid for f in facts), ZERO),
        "refunds": sum((f.refunded for f in facts), ZERO),
        "vendor_payments": sum((b.vendor_paid for b in bookings), ZERO),
    }


def reconcile(db: Session, trip_id: UUID, close: bool, user_id: UUID) -> dict:
    trip, me, finance = _change(db, trip_id, user_id, P.FINANCE_RECONCILE)
    if close and not can(me, P.TRIP_CLOSE):
        raise denied()
    figures = _figures(db, trip_id, finance.tolerance)
    if close:
        if trip.status != "completed":
            raise conflict("Mark the trip completed before closing it")
        if not figures["can_close"]:
            raise conflict("The trip cannot close yet: " + "; ".join(figures["blockers"]))
        finance.closed_at, finance.closed_by, trip.status = utc_now(), user_id, "closed"
    row = FinancialReconciliation(trip_id=trip_id, closed=close, actor_id=user_id,
                                  figures=json.loads(json.dumps(figures, default=str)))
    db.add(row)
    db.flush()
    audit.record(db, user_id, "trip.closed" if close else "finance.reconciled", "reconciliation", row.id,
                 trip_id=trip_id, data={"variance": figures["variance"], "tolerance": finance.tolerance})
    db.commit()
    return figures | {"id": row.id, "closed": close}


def set_tolerance(db: Session, trip_id: UUID, tolerance: Decimal, reason: str, user_id: UUID) -> None:
    _, _, finance = _change(db, trip_id, user_id, P.FINANCE_RECONCILE)
    old, finance.tolerance = finance.tolerance, tolerance
    audit.record(db, user_id, "finance.tolerance_changed", "trip", trip_id, trip_id=trip_id, reason=reason,
                 data={"from": old, "to": tolerance})
    db.commit()


def _csv(rows: list[list]) -> str:
    def cell(value):
        # Spreadsheets run text that starts like a formula; amounts stay numeric.
        return "'" + value if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r") else value
    out = io.StringIO()
    csv.writer(out).writerows([cell("" if v is None else v) for v in row] for row in rows)
    return out.getvalue()


def _statement_rows(db: Session, facts: list[Facts], names: dict[UUID, str]) -> list[list]:
    rows = [["Golfer", "Item", "Part", "Pay to", "Due", "Share", "Adjustments", "Confirmed paid", "Refunded",
             "Balance", "Status", "Obligation reference"]]
    return rows + [[names[f.obligation.participant_id], f.commitment.description, f.obligation.component,
                    _recipient(db, f.commitment), f.due_date, f.charged, f.adjusted, f.paid, f.refunded, f.balance,
                    f.status, str(f.obligation.id)] for f in facts]


def _payment_rows(db: Session, names: dict[UUID, str], *where) -> list[list]:
    rows = [["Payment reference", "Payer", "Recipient", "Amount", "Date paid", "Method", "Status", "Recorded at"]]
    return rows + [[str(p.id), names[p.payer_id], p.recipient_name, p.amount, p.paid_on, p.method_label, p.status,
                    p.created_at.isoformat()]
                   for p in db.scalars(select(PaymentRecord).where(*where).order_by(PaymentRecord.created_at))]


def statement_csv(db: Session, trip_id: UUID, user_id: UUID) -> str:
    trip, me = require_trip_permission(db, user_id, trip_id, P.FINANCE_VIEW_OWN)
    names = names_by_participant(db, trip_id)
    return _csv([["Statement", trip.name], ["Generated", utc_now().isoformat()], [NOTICE], [],
                 *_statement_rows(db, load_facts(db, ParticipantObligation.participant_id == me.id), names), [],
                 *_payment_rows(db, names, PaymentRecord.payer_id == me.id)])


def export_csv(db: Session, trip_id: UUID, user_id: UUID) -> str:
    trip, _ = require_trip_permission(db, user_id, trip_id, P.FINANCE_EXPORT)
    names, bookings = names_by_participant(db, trip_id), load_bookings(db, trip_id)
    finance = db.get(TripFinance, trip_id)
    figures = _figures(db, trip_id, finance.tolerance if finance else Decimal("1.00"))
    text = _csv([
        ["Reconciliation export", trip.name], ["Generated", utc_now().isoformat()], [NOTICE], [],
        ["Booking", "Vendor", "Status", "Cost", "Allocated", "Unallocated", "Collected", "Vendor paid", "Exposed",
         "Booking reference"],
        *[[b.commitment.description, b.commitment.vendor, b.commitment.status, b.cost, b.allocated, b.unallocated,
           b.collected, b.vendor_paid, b.exposed, str(b.commitment.id)] for b in bookings], [],
        *_statement_rows(db, [f for b in bookings for f in b.facts], names), [],
        *_payment_rows(db, names, PaymentRecord.trip_id == trip_id), [],
        ["Funding that is not a golfer's share", "Amount"], *[[k.replace("_", " "), v] for k, v in figures["funding"].items()], [],
        ["Adjustments to shares", "Amount"], *[[k.replace("_", " "), v] for k, v in figures["adjustments"].items()], [],
        ["Unexplained variance", figures["variance"]], ["Tolerance", figures["tolerance"]],
        *[["Open item", i["text"], i["amount"]] for i in figures["items"]]])
    audit.record(db, user_id, "finance.exported", "trip", trip_id, trip_id=trip_id)
    db.commit()
    return text
