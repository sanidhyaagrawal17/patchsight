"""Tests verifying exact cent rounding across pricing and formatter modules."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from formatter import format_invoice_summary
from pricing import calculate_invoice_totals


def test_discount_and_tax_round_half_up() -> None:
    # subtotal = 1999 cents ($19.99)
    # 15% discount = 299.85 -> rounds half-up to 300 cents ($3.00)
    # taxable = 1699 cents ($16.99)
    # 8.25% tax = 140.1675 -> 140 cents ($1.40)
    # total = 1699 + 140 = 1839 cents ($18.39)
    totals = calculate_invoice_totals(1999, discount_percent=15.0, tax_rate=0.0825)
    assert totals["discount_cents"] == 300
    assert totals["tax_cents"] == 140
    assert totals["total_cents"] == 1839


def test_fractional_tax_cents_not_truncated() -> None:
    # subtotal = 4995 cents ($49.95)
    # 10% discount = 499.5 -> rounds half-up to 500 cents ($5.00)
    # taxable = 4495 cents ($44.95)
    # 7.5% tax = 337.125 -> 337 cents ($3.37)
    # total = 4495 + 337 = 4832 cents ($48.32)
    totals = calculate_invoice_totals(4995, discount_percent=10.0, tax_rate=0.075)
    assert totals["discount_cents"] == 500
    assert totals["tax_cents"] == 337
    assert totals["total_cents"] == 4832


def test_tax_rounds_up_at_half_cent() -> None:
    # subtotal = 1000 cents ($10.00), no discount
    # 8.75% tax = 87.5 -> rounds half-up to 88 cents ($0.88)
    totals = calculate_invoice_totals(1000, discount_percent=0.0, tax_rate=0.0875)
    assert totals["tax_cents"] == 88
    assert totals["total_cents"] == 1088

    summary = format_invoice_summary(1000, discount_percent=0.0, tax_rate=0.0875)
    assert summary["tax"] == "$0.88"
    assert summary["total"] == "$10.88"
    assert summary["total_cents"] == 1088


def test_formatter_matches_pricing_on_coupon_order() -> None:
    summary = format_invoice_summary(1999, discount_percent=15.0, tax_rate=0.0825)
    assert summary["discount"] == "$3.00"
    assert summary["tax"] == "$1.40"
    assert summary["total"] == "$18.39"
    assert summary["total_cents"] == 1839
