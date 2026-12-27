from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.core.api import DB, CurrentUser
from app.modules.finance import payments, service
from app.modules.finance import schemas as s

router = APIRouter(tags=["Finance"])


@router.get("/trips/{trip_id}/finance/me")
def mine(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.my_finances(db, trip_id, user.id)


@router.get("/trips/{trip_id}/finance")
def overview(trip_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.overview(db, trip_id, user.id)


@router.get("/trips/{trip_id}/finance/changes")
def changes(trip_id: UUID, db: DB, user: CurrentUser, remove: Annotated[list[UUID], Query()] = [],
            add: Annotated[list[UUID], Query()] = []) -> list[dict]:
    return service.pending_changes(db, trip_id, user.id, remove, add)


def _file(text: str, name: str) -> Response:
    return Response("\ufeff" + text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})


@router.get("/trips/{trip_id}/finance/me/statement")
def statement(trip_id: UUID, db: DB, user: CurrentUser) -> Response:
    return _file(service.statement_csv(db, trip_id, user.id), "trip-statement")


@router.get("/trips/{trip_id}/finance/export")
def export(trip_id: UUID, db: DB, user: CurrentUser) -> Response:
    return _file(service.export_csv(db, trip_id, user.id), "trip-reconciliation")


@router.put("/trips/{trip_id}/finance/tolerance", status_code=204)
def tolerance(trip_id: UUID, data: s.ToleranceIn, db: DB, user: CurrentUser) -> None:
    service.set_tolerance(db, trip_id, data.tolerance, data.reason, user.id)


@router.post("/trips/{trip_id}:reconcile-financials")
def reconcile(trip_id: UUID, data: s.ReconcileIn, db: DB, user: CurrentUser) -> dict:
    return service.reconcile(db, trip_id, data.close, user.id)


@router.get("/trips/{trip_id}/payment-reminders")
def reminder_preview(trip_id: UUID, db: DB, user: CurrentUser) -> list[dict]:
    return service.reminder_preview(db, trip_id, user.id)


@router.post("/trips/{trip_id}/payment-reminders")
def send_reminders(trip_id: UUID, data: s.RemindIn, db: DB, user: CurrentUser) -> dict:
    return {"sent": service.send_reminders(db, trip_id, data.participant_ids, user.id)}


@router.post("/trips/{trip_id}/obligation-exemptions", status_code=204)
def exempt(trip_id: UUID, data: s.ExemptionIn, db: DB, user: CurrentUser) -> None:
    service.set_exemption(db, trip_id, data, user.id)


@router.post("/trips/{trip_id}/obligation-exemptions/{participant_id}:remove", status_code=204)
def unexempt(trip_id: UUID, participant_id: UUID, data: s.ReasonIn, db: DB, user: CurrentUser) -> None:
    service.remove_exemption(db, trip_id, participant_id, data.reason, user.id)


@router.post("/trips/{trip_id}/cost-commitments", status_code=201)
def create_commitment(trip_id: UUID, data: s.CommitmentIn, db: DB, user: CurrentUser) -> dict:
    return {"id": service.create_commitment(db, trip_id, data, user.id)}


@router.post("/commitments/{commitment_id}/entries", status_code=204)
def commitment_entry(commitment_id: UUID, data: s.CommitmentEntryIn, db: DB, user: CurrentUser) -> None:
    service.add_commitment_entry(db, commitment_id, data, user.id)


@router.post("/commitments/{commitment_id}/vendor-payments", status_code=201)
def vendor_payment(commitment_id: UUID, data: s.VendorPaymentIn, db: DB, user: CurrentUser) -> dict:
    return {"id": service.record_vendor_payment(db, commitment_id, data, user.id)}


@router.post("/vendor-payments/{payment_id}:reverse", status_code=204)
def reverse_vendor_payment(payment_id: UUID, data: s.ReasonIn, db: DB, user: CurrentUser) -> None:
    service.reverse_vendor_payment(db, payment_id, data.reason, user.id)


@router.post("/commitments/{commitment_id}:confirm", status_code=204)
def confirm_commitment(commitment_id: UUID, db: DB, user: CurrentUser) -> None:
    service.confirm_commitment(db, commitment_id, user.id)


@router.post("/commitments/{commitment_id}:cancel", status_code=204)
def cancel_commitment(commitment_id: UUID, data: s.CancelIn, db: DB, user: CurrentUser) -> None:
    service.cancel_commitment(db, commitment_id, data.retained_amount, data.reason, user.id)


@router.post("/commitments/{commitment_id}:allocate")
def allocate(commitment_id: UUID, data: s.AllocateIn, db: DB, user: CurrentUser) -> dict:
    return service.allocate(db, commitment_id, data, user.id)


@router.get("/obligations/{obligation_id}/history")
def history(obligation_id: UUID, db: DB, user: CurrentUser) -> dict:
    return service.obligation_history(db, obligation_id, user.id)


@router.post("/obligations/{obligation_id}/credit-transfers", status_code=204)
def transfer_credit(obligation_id: UUID, data: s.CreditTransferIn, db: DB, user: CurrentUser) -> None:
    service.transfer_credit(db, obligation_id, data, user.id)


@router.put("/commitments/{commitment_id}/due-dates", status_code=204)
def set_due_dates(commitment_id: UUID, data: s.DueDatesIn, db: DB, user: CurrentUser) -> None:
    service.set_due_dates(db, commitment_id, data, user.id)


@router.post("/obligations/{obligation_id}/adjustments", status_code=204)
def adjust(obligation_id: UUID, data: s.AdjustmentIn, db: DB, user: CurrentUser) -> None:
    service.adjust(db, obligation_id, data, user.id)


@router.post("/obligations/{obligation_id}/payment-records", status_code=201)
def record_payment(obligation_id: UUID, data: s.PaymentIn, db: DB, user: CurrentUser) -> dict:
    return payments.record_payment(db, obligation_id, data, user.id)


@router.post("/payment-records/{payment_id}:confirm")
def decide(payment_id: UUID, data: s.PaymentDecision, db: DB, user: CurrentUser) -> dict:
    """One decision command: confirm, reject or dispute."""
    return payments.decide(db, payment_id, data, user.id)


@router.post("/payment-records/{payment_id}:reverse", status_code=204)
def reverse(payment_id: UUID, data: s.ReasonIn, db: DB, user: CurrentUser) -> None:
    payments.reverse_payment(db, payment_id, data.reason, user.id)


@router.get("/payment-records/{payment_id}/evidence")
def evidence(payment_id: UUID, db: DB, user: CurrentUser) -> dict:
    return payments.read_evidence(db, payment_id, user.id)


@router.post("/resolution-tasks/{task_id}:resolve")
def resolve(task_id: UUID, data: s.ResolveIn, db: DB, user: CurrentUser) -> dict:
    return payments.resolve_dispute(db, task_id, data, user.id)
