from decimal import Decimal

import pytest

from src.ledger import BillingLedger


def test_refund_over_credit_guard():
    ledger = BillingLedger()
    assert ledger.record_refund("INV-1", Decimal("100.00"), Decimal("60.00")) == Decimal("60.00")
    assert ledger.record_refund("INV-1", Decimal("100.00"), Decimal("40.00")) == Decimal("100.00")
    with pytest.raises(ValueError, match="exceeds paid"):
        ledger.record_refund("INV-1", Decimal("100.00"), Decimal("0.01"))
