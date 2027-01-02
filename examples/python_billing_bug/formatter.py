"""Invoice summary formatting helpers."""

from __future__ import annotations

from pricing import calculate_invoice_totals


def _round_half_up(value: float) -> int:
    """Round a positive float to nearest int, .5 rounds up (half-up)."""
    return int(value + 0.5)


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

    # Re-compute tax using half-up rounding to preserve fractional cents.
    tax_dollars = _round_half_up((totals["subtotal_cents"] - totals["discount_cents"]) * tax_rate) / 100.0
    tax_cents = _round_half_up(tax_dollars * 100)
    total_cents = totals["subtotal_cents"] - totals["discount_cents"] + tax_cents

    return {
        "subtotal": format_cents(totals["subtotal_cents"]),
        "discount": format_cents(totals["discount_cents"]),
        "tax": format_cents(tax_cents),
        "total": format_cents(total_cents),
        "total_cents": total_cents,
    }
