from decimal import Decimal

from src.ledger import BillingLedger


def test_idempotency_key_scoped_by_tenant():
    ledger = BillingLedger()
    assert ledger.record_payment("tenant-a", "req-1", Decimal("50.00")) == (True, Decimal("50.00"))
    # Same tenant + same key is deduplicated
    assert ledger.record_payment("tenant-a", "req-1", Decimal("99.00")) == (False, Decimal("50.00"))
    # Different tenant + same key must NOT collide
    assert ledger.record_payment("tenant-b", "req-1", Decimal("75.00")) == (True, Decimal("75.00"))
