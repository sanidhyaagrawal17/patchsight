from decimal import Decimal

import pytest

from src.ledger import BillingLedger
from src.models import CreditNote


def test_credit_note_single_application():
    ledger = BillingLedger()
    note = CreditNote(note_id="CN-100", amount=Decimal("25.00"))
    assert ledger.apply_credit_note(Decimal("100.00"), note) == Decimal("75.00")
    with pytest.raises(ValueError, match="already applied"):
        ledger.apply_credit_note(Decimal("75.00"), note)
