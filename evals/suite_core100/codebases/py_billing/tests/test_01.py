from decimal import Decimal

from src.invoice import build_invoice
from src.models import LineItem
from src.tax import compute_split_tax, total_tax_from_breakdown


def test_split_tax_decimal_rounding():
    rates = {
        "state": Decimal("0.0025"),
        "county": Decimal("0.015"),
        "city": Decimal("0.0125"),
    }
    breakdown = compute_split_tax(Decimal("10.00"), rates)
    assert breakdown == {
        "state": Decimal("0.03"),
        "county": Decimal("0.15"),
        "city": Decimal("0.13"),
    }
    assert total_tax_from_breakdown(breakdown) == Decimal("0.31")
    inv = build_invoice(
        [LineItem(sku="A", description="Item", quantity=1, unit_price=Decimal("10.00"))],
        rates,
    )
    assert inv.tax_total == Decimal("0.31")
    assert sum(inv.tax_breakdown.values()) == inv.tax_total
