"""Invoice summary formatting helpers."""

from __future__ import annotations

import math

from pricing import calculate_invoice_totals


def format_cents(cents: int) -> str:
    """Format integer cents as a USD string like ``$19.99``."""
    sign = "-" if cents < 0 else ""
    abs_cents = abs(cents)
    return f"{sign}${abs_cents // 100}.{abs_cents % 100:02d}"


def format_invoice_summary(
    subtotal_cents: int,
    discount_percent: float = 0.0,
    tax_rate: float = 0.0825,
) -> dict[str, object]:
    """Compute and format a human-readable invoice summary."""
    totals = calculate_invoice_totals(
        subtotal_cents=subtotal_cents,
        discount_percent=discount_percent,
        tax_rate=tax_rate,
    )

    # Round half-up to nearest cent to avoid truncation loss.
    tax_dollars = int((totals["subtotal_cents"] - totals["discount_cents"]) * tax_rate + 0.5) / 100.0
    tax_cents = int(tax_dollars * 100 + 0.5)
    total_cents = totals["subtotal_cents"] - totals["discount_cents"] + tax_cents

    return {
        "subtotal": format_cents(totals["subtotal_cents"]),
        "discount": format_cents(totals["discount_cents"]),
        "tax": format_cents(tax_cents),
        "total": format_cents(total_cents),
        "total_cents": total_cents,
    }
