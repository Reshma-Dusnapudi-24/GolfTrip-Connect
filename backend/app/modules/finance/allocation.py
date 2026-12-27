"""Money arithmetic. Pure, exact and deterministic: Decimal only, no floats, no AI."""

from collections.abc import Mapping
from datetime import date
from decimal import ROUND_DOWN, Decimal

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
DUE_SOON_DAYS = 14


class AllocationError(ValueError):
    pass


def split(amount: Decimal, weights: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """Divide amount by weight so the parts always sum to exactly amount.

    Everyone gets their share rounded down to the cent; the remaining cents go one
    each to the largest remainders, then in key order.
    """
    total = sum(weights.values(), Decimal(0))
    if amount < 0 or total <= 0 or any(w < 0 for w in weights.values()):
        raise AllocationError("Weights must be zero or more and add up to more than zero")
    exact = {k: amount * w / total for k, w in weights.items()}
    parts = {k: v.quantize(CENT, ROUND_DOWN) for k, v in exact.items()}
    spare = int((amount - sum(parts.values(), ZERO)) / CENT)
    for key in sorted(exact, key=lambda k: (parts[k] - exact[k], k))[:spare]:
        parts[key] += CENT
    return parts


def allocate(method: str, amount: Decimal, people: list[str], values: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """Method-specific validation, then an exact split of amount across people."""
    if not people:
        raise AllocationError("Choose at least one golfer")
    if method in ("equal", "selected"):
        return split(amount, {p: Decimal(1) for p in people})
    missing = [p for p in people if p not in values]
    if missing:
        raise AllocationError(f"{len(missing)} golfer(s) have no value for this method")
    chosen = {p: values[p] for p in people}
    if method == "exact":
        if sum(chosen.values(), ZERO) != amount:
            raise AllocationError(f"Exact amounts add up to {sum(chosen.values(), ZERO)}, not {amount}")
        return chosen
    if method == "percentage" and sum(chosen.values(), ZERO) != 100:
        raise AllocationError("Percentages must add up to 100")
    return split(amount, chosen)  # percentage, shares, room_type, nights, rounds


def split_deposit(total: dict[str, Decimal], deposit: Decimal) -> dict[str, tuple[Decimal, Decimal]]:
    """Break each golfer's total into (deposit, balance), proportional to the total."""
    whole = sum(total.values(), ZERO)
    if deposit <= 0 or whole <= 0:
        return {k: (ZERO, v) for k, v in total.items()}
    first = split(min(deposit, whole), total)
    return {k: (first[k], v - first[k]) for k, v in total.items()}


def derive_status(*, net: Decimal, paid: Decimal, refunded: Decimal, due_date: date | None, today: date,
                  committed: bool, disputed: bool) -> str:
    """The status is always computed from recorded facts, never set by hand (BR-08)."""
    balance = net - paid + refunded
    if disputed:
        return "disputed"
    if refunded > 0 and balance <= 0:
        return "refunded"
    if net <= 0:
        return "waived"
    if balance <= 0:
        return "paid"
    if not committed:
        return "estimated"
    if due_date and due_date < today:
        return "overdue"
    if paid > refunded:
        return "partially_paid"
    if due_date and (due_date - today).days <= DUE_SOON_DAYS:
        return "due"
    return "confirmed"
