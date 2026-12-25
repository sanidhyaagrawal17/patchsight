from decimal import Decimal

from src.discounts import compute_tiered_price


def test_tiered_volume_pricing_boundary():
    tiers = [
        (10, Decimal("10.00")),
        (50, Decimal("8.00")),
        (100, Decimal("5.00")),
    ]
    assert compute_tiered_price(10, tiers) == Decimal("100.00")
    # 11 units = 10 * 10 + 1 * 8 = 108.00
    assert compute_tiered_price(11, tiers) == Decimal("108.00")
    # 55 units = 10 * 10 + 40 * 8 + 5 * 5 = 445.00
    assert compute_tiered_price(55, tiers) == Decimal("445.00")
