"""Hand-calculated money splits. Expected values are written out, never computed by the code under test."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.modules.finance.allocation import AllocationError, allocate, derive_status, split, split_deposit


def test_equal_split_gives_spare_cents_in_key_order():
    assert allocate("equal", D("100.00"), ["b", "a", "c"], {}) == {"a": D("33.34"), "b": D("33.33"), "c": D("33.33")}


def test_shares_spare_cent_goes_to_largest_remainder():
    # 10.00 over 1:1:4 = 1.6667, 1.6667, 6.6667 -> 1.66 + 1.66 + 6.66 = 9.98, two cents to a and b
    assert allocate("shares", D("10.00"), ["a", "b", "c"], {"a": D(1), "b": D(1), "c": D(4)}) == {
        "a": D("1.67"), "b": D("1.67"), "c": D("6.66")}


def test_percentage():
    assert allocate("percentage", D("250.00"), ["a", "b"], {"a": D("37.5"), "b": D("62.5")}) == {
        "a": D("93.75"), "b": D("156.25")}
    with pytest.raises(AllocationError, match="100"):
        allocate("percentage", D(250), ["a", "b"], {"a": D(50), "b": D(49)})


def test_exact_must_match_total():
    assert allocate("exact", D("30.00"), ["a", "b"], {"a": D("10.50"), "b": D("19.50")})["b"] == D("19.50")
    with pytest.raises(AllocationError, match="add up"):
        allocate("exact", D("30.00"), ["a", "b"], {"a": D(10), "b": D(19)})


@pytest.mark.parametrize("method", ["nights", "rounds", "room_type", "shares"])
def test_weighted_methods(method):
    # 1200 over 3 + 3 + 2 = 8 units of 150
    assert allocate(method, D("1200.00"), ["a", "b", "c"], {"a": D(3), "b": D(3), "c": D(2)}) == {
        "a": D("450.00"), "b": D("450.00"), "c": D("300.00")}


def test_rejects_missing_values_nobody_and_zero_weights():
    for people, values in (([], {}), (["a", "b"], {"a": D(1)}), (["a"], {"a": D(0)}), (["a"], {"a": D(-1)})):
        with pytest.raises(AllocationError):
            allocate("shares", D(10), people, values)


@pytest.mark.parametrize("cents", [0, 1, 7, 99, 100, 12345, 999999])
@pytest.mark.parametrize("n", [1, 3, 7, 12])
def test_split_always_conserves_every_cent(cents, n):
    parts = split(D(cents) / 100, {str(i): D(i % 4 + 1) for i in range(n)})
    assert sum(parts.values()) == D(cents) / 100 and all(v >= 0 for v in parts.values())


def test_deposit_is_part_of_the_total():
    assert split_deposit({"a": D("60.00"), "b": D("40.00")}, D("25.00")) == {
        "a": (D("15.00"), D("45.00")), "b": (D("10.00"), D("30.00"))}


BASE = dict(net=D(100), paid=D(0), refunded=D(0), due_date=date(2027, 3, 31), today=date(2027, 3, 1),
            committed=True, disputed=False)


@pytest.mark.parametrize("change, expected", [
    ({}, "confirmed"),
    ({"committed": False}, "estimated"),
    ({"today": date(2027, 3, 17)}, "due"),
    ({"today": date(2027, 3, 16)}, "confirmed"),
    ({"today": date(2027, 3, 31)}, "due"),
    ({"today": date(2027, 4, 1)}, "overdue"),
    ({"paid": D(40)}, "partially_paid"),
    ({"paid": D(40), "today": date(2027, 4, 1)}, "overdue"),
    ({"paid": D(100)}, "paid"),
    ({"net": D(0)}, "waived"),
    ({"net": D(0), "paid": D(100), "refunded": D(100)}, "refunded"),
    ({"paid": D(100), "disputed": True}, "disputed"),
])
def test_status_is_derived(change, expected):
    assert derive_status(**(BASE | change)) == expected
