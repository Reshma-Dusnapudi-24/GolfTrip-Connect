"""Golf package inventory behind one interface. Only the mock exists: nothing here is bookable."""

from decimal import Decimal
from typing import Protocol


class Inventory(Protocol):
    name: str
    is_mock: bool

    def offers(self) -> list[dict]: ...


class MockInventory:
    name = "Mock golf package supplier (sample data, not bookable)"
    is_mock = True

    def offers(self) -> list[dict]:
        return [
            {"ref": "mock-sandhills", "title": "Sample Sandhills package", "kind": "package", "price_amount": Decimal("1890.00"),
             "price_basis": "per_person", "golf_rounds": 3, "lodging": "Sample lodge, shared rooms",
             "inclusions": "Three rounds, three nights, breakfast", "exclusions": "Flights, caddie fees",
             "cancellation": "Sample terms: free until 60 days before", "loyalty_benefits": "Sample member rate"},
            {"ref": "mock-coastal", "title": "Sample Coastal links package", "kind": "package", "price_amount": Decimal("2450.00"),
             "price_basis": "per_person", "golf_rounds": 4, "lodging": "Sample cottages, private rooms",
             "inclusions": "Four rounds, four nights", "exclusions": "Flights, meals",
             "cancellation": "Sample terms: deposit is not refundable", "loyalty_benefits": None},
            {"ref": "mock-desert", "title": "Sample Desert weekend", "kind": "package", "price_amount": Decimal("1240.00"),
             "price_basis": "per_person", "golf_rounds": 2, "lodging": "Sample resort, shared rooms",
             "inclusions": "Two rounds, two nights, cart", "exclusions": "Flights, dinner",
             "cancellation": "Sample terms: free until 30 days before", "loyalty_benefits": "Sample club rental credit"},
        ]


def get_inventory() -> Inventory:
    return MockInventory()
