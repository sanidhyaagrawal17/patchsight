from datetime import date
from decimal import Decimal

from src.models import Subscription
from src.proration import compute_mid_cycle_upgrade_balance


def test_mid_cycle_upgrade_balance_inclusive():
    sub = Subscription(
        sub_id="sub_1",
        plan_price=Decimal("30.00"),
        period_start=date(2025, 4, 1),
        period_end=date(2025, 4, 30),
    )
    # Changing on April 16 leaves 15 days (16..30 inclusive) out of 30 => half cycle
    balance = compute_mid_cycle_upgrade_balance(sub, Decimal("90.00"), date(2025, 4, 16))
    assert balance == Decimal("30.00")
    # Changing on final day (April 30) = 1/30 of (90 - 30) = 2.00
    assert compute_mid_cycle_upgrade_balance(sub, Decimal("90.00"), date(2025, 4, 30)) == Decimal("2.00")
