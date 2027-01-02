"""Invoice pricing engine with coupon discounts and fractional tax calculation."""

from __future__ import annotations

import math


def calculate_invoice_totals(
    subtotal_cents: int,
    discount_percent: float = 0.0,
    tax_rate: float = 0.0825,
) -> dict[str, int]:
    """Calculate subtotal, discount, tax, and total in integer cents.

    Args:
        subtotal_cents: Pre-discount subtotal in integer cents.
        discount_percent: Coupon discount percentage (0-100).
        tax_rate: Fractional tax rate applied to discounted subtotal (e.g. 0.0825).

    Returns:
        Dict with keys: subtotal_cents, discount_cents, tax_cents, total_cents.
    """
    if subtotal_cents < 0:
        raise ValueError("subtotal_cents must be non-negative")
    if not (0.0 <= discount_percent <= 100.0):
        raise ValueError("discount_percent must be between 0 and 100")
    if tax_rate < 0.0:
        raise ValueError("tax_rate must be non-negative")

    # Round half-up to nearest cent to avoid truncation loss.
    discount_cents = int(subtotal_cents * (discount_percent / 100.0) + 0.5)
    taxable_cents = subtotal_cents - discount_cents
    tax_cents = int(taxable_cents * tax_rate + 0.5)
    total_cents = taxable_cents + tax_cents

    return {
        "subtotal_cents": subtotal_cents,
        "discount_cents": discount_cents,
        "tax_cents": tax_cents,
        "total_cents": total_cents,
    }
