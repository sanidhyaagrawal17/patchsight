from decimal import Decimal

from src.invoice import build_invoice
from src.models import LineItem
from src.tax import compute_taxable_subtotal


def test_tax_exempt_subtotal_excluded():
    items = [
        LineItem(sku="TAX", description="Cloud Hosting", quantity=1, unit_price=Decimal("100.00"), tax_exempt=False),
        LineItem(sku="EXM", description="Donation", quantity=1, unit_price=Decimal("50.00"), tax_exempt=True),
    ]
    assert compute_taxable_subtotal(items) == Decimal("100.00")
    inv = build_invoice(items, {"vat": Decimal("0.20")})
    assert inv.subtotal == Decimal("150.00")
    assert inv.taxable_subtotal == Decimal("100.00")
    assert inv.tax_total == Decimal("20.00")
    assert inv.grand_total == Decimal("170.00")
