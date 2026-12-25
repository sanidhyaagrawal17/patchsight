from decimal import Decimal

from src.tax import convert_currency


def test_fx_rounding_half_up_symmetry():
    # 1.005 * 1.00 = 1.005 -> HALF_UP is 1.01 (banker's rounding would give 1.00)
    assert convert_currency(Decimal("1.005"), Decimal("1.00")) == Decimal("1.01")
    # 1.005 / 1.00 = 1.005 -> HALF_UP is 1.01
    assert convert_currency(Decimal("1.005"), Decimal("1.00"), inverse=True) == Decimal("1.01")
    assert convert_currency(Decimal("100.00"), Decimal("0.80"), inverse=True) == Decimal("125.00")
