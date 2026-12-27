"""Records of payments golfers made to each other or a vendor outside GolfTrip Connect."""

from collections import defaultdict
from uuid import UUID

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.api import conflict, denied, invalid, utc_now
from app.core.config import settings
from app.modules.audit import service as audit
from app.modules.authorization.permissions import Permission as P
from app.modules.finance.ledger import latest_today, load_facts, refresh_statuses
from app.modules.finance.models import ParticipantObligation, PaymentAllocation, PaymentRecord, ResolutionTask, TripCostCommitment
from app.modules.finance.schemas import PaymentDecision, PaymentIn, ResolveIn
from app.modules.finance.service import _change, _recipient, usd
from app.modules.identity.models import User
from app.modules.notifications.service import notify
from app.modules.trips.authorization import require_trip_permission
from app.modules.trips.models import TripParticipant
from app.modules.trips.people import can, names_by_participant, with_permission


def _cipher() -> Fernet:
    if not settings.FINANCE_ENCRYPTION_KEY:
        raise HTTPException(503, "Payment evidence is unavailable: no encryption key is configured")
    return Fernet(settings.FINANCE_ENCRYPTION_KEY)


def _may_decide(db: Session, payment: PaymentRecord, me: TripParticipant) -> bool:
    """The recipient or a finance manager decides. Nobody approves their own payment to
    someone else while another person is able to."""
    if payment.recipient_user_id == me.user_id:
        return True
    if not can(me, P.PAYMENT_CONFIRM):
        return False
    if payment.payer_id != me.id:
        return True
    others = {*with_permission(db, payment.trip_id, P.PAYMENT_CONFIRM), payment.recipient_user_id} - {me.user_id, None}
    return not others


def present_payments(db: Session, user_id: UUID, *where) -> list[dict]:
    payments = db.scalars(select(PaymentRecord).where(*where).order_by(PaymentRecord.created_at.desc())).all()
    if not payments:
        return []
    names = names_by_participant(db, payments[0].trip_id)
    me = db.scalar(select(TripParticipant).where(TripParticipant.trip_id == payments[0].trip_id,
                                                 TripParticipant.user_id == user_id))
    lines = defaultdict(list)
    for a, o, c in db.execute(
            select(PaymentAllocation, ParticipantObligation, TripCostCommitment)
            .join(ParticipantObligation, ParticipantObligation.id == PaymentAllocation.obligation_id)
            .join(TripCostCommitment, TripCostCommitment.id == ParticipantObligation.commitment_id)
            .where(PaymentAllocation.payment_id.in_([p.id for p in payments]))):
        lines[a.payment_id].append({"obligation_id": o.id, "description": c.description,
                                    "component": o.component, "amount": a.amount})
    reversed_ids = set(db.scalars(select(PaymentRecord.corrects_id).where(
        PaymentRecord.corrects_id.in_([p.id for p in payments]))))
    return [{
        "id": p.id, "payer": names[p.payer_id], "payer_id": p.payer_id, "recipient": p.recipient_name,
        "amount": p.amount, "currency": p.currency, "paid_on": p.paid_on, "method_label": p.method_label,
        "reference": p.reference, "has_evidence": p.evidence_cipher is not None, "status": p.status,
        "decision_reason": p.decision_reason, "corrects_id": p.corrects_id, "reversed": p.id in reversed_ids,
        "created_at": p.created_at, "allocations": lines[p.id],
        "can_decide": p.status == "submitted" and _may_decide(db, p, me),
        "can_dispute": p.status in ("submitted", "rejected") and (p.payer_id == me.id or _may_decide(db, p, me)),
    } for p in payments]


def present_disputes(db: Session, trip_id: UUID) -> list[dict]:
    rows = db.scalars(select(ResolutionTask).where(ResolutionTask.trip_id == trip_id).order_by(ResolutionTask.created_at))
    return [{"id": t.id, "payment_id": t.payment_id, "assertions": t.assertions, "outcome": t.outcome,
             "resolution": t.resolution, "resolved_at": t.resolved_at} for t in rows]


def record_payment(db: Session, obligation_id: UUID, data: PaymentIn, user_id: UUID) -> dict:
    target = db.get(ParticipantObligation, obligation_id)
    if target is None:
        raise denied()
    trip, me, _ = _change(db, target.trip_id, user_id, P.PAYMENT_RECORD_OWN)
    if target.participant_id != me.id and not can(me, P.PAYMENT_CONFIRM):
        raise denied()
    lines = {line.obligation_id: line.amount for line in data.allocations or []} or {obligation_id: data.amount}
    replay = db.scalar(select(PaymentRecord).where(PaymentRecord.submitted_by == user_id,
                                                   PaymentRecord.idempotency_key == data.idempotency_key))
    if replay:
        before = dict(db.execute(select(PaymentAllocation.obligation_id, PaymentAllocation.amount)
                                 .where(PaymentAllocation.payment_id == replay.id)).all())
        if before != lines or (replay.amount, replay.paid_on) != (data.amount, data.paid_on):
            raise conflict("That request ID was already used for a different payment")
        return present_payments(db, user_id, PaymentRecord.id == replay.id)[0]
    if data.paid_on > latest_today():
        raise invalid("The payment date cannot be in the future")
    if len(lines) != len(data.allocations or [1]) or sum(lines.values()) != data.amount:
        raise invalid("Split the full payment across different items")
    facts = load_facts(db, ParticipantObligation.id.in_(lines), ParticipantObligation.participant_id == target.participant_id)
    if len(facts) != len(lines):
        raise denied()
    if len({(f.commitment.recipient_user_id, _recipient(db, f.commitment)) for f in facts}) != 1:
        raise invalid("Those items are paid to different people. Record one payment for each.")
    for f in facts:
        if f.commitment.status == "estimated":
            raise conflict(f"{f.commitment.description} is still an estimate. Wait until it is confirmed.")
        if f.on_hold:
            raise conflict(f"{f.commitment.description} was cancelled. Wait for the new split before paying.")
        if lines[f.obligation.id] > f.payable:
            raise invalid(f"Only {usd(f.payable)} is left to pay for {f.commitment.description}")
    first = facts[0].commitment
    payment = PaymentRecord(
        trip_id=trip.id, payer_id=target.participant_id, recipient_user_id=first.recipient_user_id,
        recipient_name=_recipient(db, first), amount=data.amount, currency="USD", paid_on=data.paid_on,
        method_label=data.method_label, reference=data.reference, status="submitted", submitted_by=user_id,
        evidence_cipher=_cipher().encrypt(data.evidence.encode()).decode() if data.evidence else None,
        idempotency_key=data.idempotency_key)
    db.add(payment)
    db.flush()
    db.add_all(PaymentAllocation(payment_id=payment.id, obligation_id=oid, amount=amount) for oid, amount in lines.items())
    audit.record(db, user_id, "payment.submitted", "payment", payment.id, trip_id=trip.id,
                 data={"amount": data.amount, "paid_on": data.paid_on})
    deciders = ({first.recipient_user_id} if first.recipient_user_id else
                set(with_permission(db, trip.id, P.PAYMENT_CONFIRM))) - {user_id}
    name = names_by_participant(db, trip.id)[payment.payer_id]
    notify(db, deciders, "payment", f"{name} recorded a payment of {usd(data.amount)}",
           "Check that it arrived, then confirm or reject it.", trip_id=trip.id, link=f"/trips/{trip.id}/money")
    db.commit()
    return present_payments(db, user_id, PaymentRecord.id == payment.id)[0]


def _load(db: Session, payment_id: UUID, user_id: UUID) -> tuple[PaymentRecord, TripParticipant]:
    payment = db.get(PaymentRecord, payment_id)
    if payment is None:
        raise denied()
    _, me, _ = _change(db, payment.trip_id, user_id, P.FINANCE_VIEW_OWN)
    db.refresh(payment)
    if payment.payer_id != me.id and payment.recipient_user_id != user_id and not can(me, P.FINANCE_VIEW_ALL):
        raise denied()
    return payment, me


def _settle(db: Session, payment: PaymentRecord, actor_id: UUID, reason: str) -> None:
    db.flush()
    ids = select(PaymentAllocation.obligation_id).where(PaymentAllocation.payment_id == payment.id)
    refresh_statuses(db, load_facts(db, ParticipantObligation.id.in_(ids)), actor_id, reason, f"payment:{payment.id}")


def decide(db: Session, payment_id: UUID, data: PaymentDecision, user_id: UUID) -> dict:
    payment, me = _load(db, payment_id, user_id)
    deciding = _may_decide(db, payment, me)
    if data.action == "dispute":
        if not deciding and payment.payer_id != me.id:
            raise denied()
        if payment.status not in ("submitted", "rejected"):
            raise conflict(f"This payment is already {payment.status}")
        if db.scalar(select(ResolutionTask.id).where(ResolutionTask.payment_id == payment.id).limit(1)):
            raise conflict("This payment has already been through a dispute")
        db.add(ResolutionTask(trip_id=payment.trip_id, payment_id=payment.id, assertions=_assertions(db, payment, me, data.reason)))
        payment.status = "disputed"
    else:
        if not deciding:
            raise denied()
        if payment.status != "submitted":
            raise conflict(f"This payment is already {payment.status}")
        payment.status = "confirmed" if data.action == "confirm" else "rejected"
        payment.decided_by, payment.decision_reason = user_id, data.reason
    past = {"confirm": "confirmed", "reject": "rejected", "dispute": "disputed"}[data.action]
    _settle(db, payment, user_id, data.reason or "Payment confirmed as received")
    audit.record(db, user_id, f"payment.{past}", "payment", payment.id, trip_id=payment.trip_id, reason=data.reason)
    payer = db.get(TripParticipant, payment.payer_id)
    audience = {payer.user_id} | (set(with_permission(db, payment.trip_id, P.PAYMENT_CONFIRM)) if past == "disputed" else set())
    notify(db, audience - {user_id}, "payment", f"A payment of {usd(payment.amount)} was {past}",
           data.reason or "The recipient confirmed it arrived.", trip_id=payment.trip_id,
           link=f"/trips/{payment.trip_id}/money")
    db.commit()
    return present_payments(db, user_id, PaymentRecord.id == payment.id)[0]


def _assertions(db: Session, payment: PaymentRecord, me: TripParticipant, statement: str) -> list[dict]:
    names = names_by_participant(db, payment.trip_id)
    out = [{"by": names[payment.payer_id], "at": payment.created_at.isoformat(),
            "statement": f"Paid {usd(payment.amount)} to {payment.recipient_name} on {payment.paid_on} by {payment.method_label}"}]
    if payment.status == "rejected":
        decider = db.scalar(select(TripParticipant.id).where(TripParticipant.trip_id == payment.trip_id,
                                                             TripParticipant.user_id == payment.decided_by))
        out.append({"by": names.get(decider, "Organizer"), "statement": payment.decision_reason, "at": utc_now().isoformat()})
    return out + [{"by": names[me.id], "statement": statement, "at": utc_now().isoformat()}]


def resolve_dispute(db: Session, task_id: UUID, data: ResolveIn, user_id: UUID) -> dict:
    task = db.get(ResolutionTask, task_id)
    if task is None:
        raise denied()
    payment, me = _load(db, task.payment_id, user_id)
    db.refresh(task)
    if not can(me, P.PAYMENT_CONFIRM) or not _may_decide(db, payment, me):
        raise denied()
    if task.outcome:
        raise conflict("This dispute is already settled")
    task.outcome, task.resolution, task.resolved_by, task.resolved_at = data.outcome, data.reason, user_id, utc_now()
    if data.outcome == "confirm":
        lines = dict(db.execute(select(PaymentAllocation.obligation_id, PaymentAllocation.amount)
                                .where(PaymentAllocation.payment_id == payment.id)).all())
        if any(lines[f.obligation.id] > f.balance - f.pending for f in load_facts(db, ParticipantObligation.id.in_(lines))):
            raise conflict("Confirming this would collect more than is owed. Reject it, or correct the other payment first.")
    payment.status = "confirmed" if data.outcome == "confirm" else "rejected"
    payment.decided_by, payment.decision_reason = user_id, data.reason
    _settle(db, payment, user_id, data.reason)
    audit.record(db, user_id, "payment.dispute_resolved", "payment", payment.id, trip_id=payment.trip_id,
                 reason=data.reason, data={"outcome": data.outcome})
    payer = db.get(TripParticipant, payment.payer_id)
    notify(db, {payer.user_id, payment.recipient_user_id} - {None, user_id}, "payment",
           f"The dispute about {usd(payment.amount)} is settled: {payment.status}", data.reason,
           trip_id=payment.trip_id, link=f"/trips/{payment.trip_id}/money")
    db.commit()
    return present_payments(db, user_id, PaymentRecord.id == payment.id)[0]


def reverse_payment(db: Session, payment_id: UUID, reason: str, user_id: UUID) -> None:
    """Corrects a wrongly confirmed payment with an equal and opposite record. The original stays."""
    payment, me = _load(db, payment_id, user_id)
    if not can(me, P.PAYMENT_CONFIRM):
        raise denied()
    if payment.status != "confirmed" or payment.corrects_id:
        raise conflict("Only a confirmed payment can be corrected")
    if db.scalar(select(PaymentRecord.id).where(PaymentRecord.corrects_id == payment.id)):
        raise conflict("This payment was already corrected")
    lines = db.scalars(select(PaymentAllocation).where(PaymentAllocation.payment_id == payment.id)).all()
    facts = {f.obligation.id: f for f in load_facts(db, ParticipantObligation.id.in_([a.obligation_id for a in lines]))}
    if any(facts[a.obligation_id].paid - facts[a.obligation_id].refunded < a.amount for a in lines):
        raise conflict("Part of this payment was already refunded, so it cannot be reversed")
    correction = PaymentRecord(
        trip_id=payment.trip_id, payer_id=payment.payer_id, recipient_user_id=payment.recipient_user_id,
        recipient_name=payment.recipient_name, amount=-payment.amount, currency=payment.currency, paid_on=payment.paid_on,
        method_label="Correction", status="confirmed", decided_by=user_id, decision_reason=reason,
        corrects_id=payment.id, submitted_by=user_id, idempotency_key=payment.id)
    db.add(correction)
    db.flush()
    db.add_all(PaymentAllocation(payment_id=correction.id, obligation_id=a.obligation_id, amount=-a.amount) for a in lines)
    _settle(db, correction, user_id, reason)
    audit.record(db, user_id, "payment.reversed", "payment", payment.id, trip_id=payment.trip_id, reason=reason)
    payer = db.get(TripParticipant, payment.payer_id)
    notify(db, {payer.user_id} - {user_id}, "payment", f"A confirmed payment of {usd(payment.amount)} was reversed",
           reason, trip_id=payment.trip_id, link=f"/trips/{payment.trip_id}/money")
    db.commit()


def read_evidence(db: Session, payment_id: UUID, user_id: UUID) -> dict:
    payment = db.get(PaymentRecord, payment_id)
    if payment is None:
        raise denied()
    _, me = require_trip_permission(db, user_id, payment.trip_id, P.FINANCE_VIEW_OWN)
    if payment.payer_id != me.id and payment.recipient_user_id != user_id and not can(me, P.PAYMENT_CONFIRM):
        raise denied()
    if payment.evidence_cipher is None:
        raise HTTPException(404, "No evidence was added")
    try:
        text = _cipher().decrypt(payment.evidence_cipher.encode()).decode()
    except InvalidToken as exc:
        raise HTTPException(503, "This evidence cannot be read with the current encryption key") from exc
    audit.record(db, user_id, "payment.evidence_viewed", "payment", payment.id, trip_id=payment.trip_id)
    db.commit()
    return {"evidence": text}
