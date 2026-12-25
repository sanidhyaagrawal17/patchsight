from datetime import date
from decimal import Decimal

from src.proration import days_in_year, prorate_annual_amount


def test_leap_year_proration():
    assert days_in_year(2024) == 366
    assert days_in_year(2025) == 365
    # Full leap year must equal exact annual price
    assert prorate_annual_amount(Decimal("1200.00"), date(2024, 1, 1), date(2024, 12, 31)) == Decimal("1200.00")
    # Feb 29 inclusive (2024-02-01..2024-02-29 = 29 days out of 366)
    expected = (Decimal("366.00") * Decimal("29") / Decimal("366")).quantize(Decimal("0.01"))
    assert prorate_annual_amount(Decimal("366.00"), date(2024, 2, 1), date(2024, 2, 29)) == expected
