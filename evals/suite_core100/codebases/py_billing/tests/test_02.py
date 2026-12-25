from decimal import Decimal

from src.discounts import apply_stacked_coupons
from src.invoice import build_invoice
from src.models import Coupon, LineItem


def test_stacked_coupon_cap_precedence():
    coupons = [
        Coupon(code="HALF", percent_off=Decimal("40"), stackable=True),
        Coupon(code="FLAT25", amount_off=Decimal("25"), stackable=True),
    ]
    assert apply_stacked_coupons(Decimal("100.00"), coupons, global_cap_ratio=Decimal("0.50")) == Decimal("50.00")

    non_stack = [
        Coupon(code="TEN", percent_off=Decimal("10"), stackable=True),
        Coupon(code="VIP", percent_off=Decimal("30"), stackable=False),
    ]
    inv = build_invoice(
        [LineItem(sku="A", description="Plan", quantity=1, unit_price=Decimal("100.00"))],
        {"sales": Decimal("0.10")},
        coupons=non_stack,
    )
    assert inv.discount_total == Decimal("10.00")
    assert inv.taxable_subtotal == Decimal("90.00")
    assert inv.grand_total == Decimal("99.00")
