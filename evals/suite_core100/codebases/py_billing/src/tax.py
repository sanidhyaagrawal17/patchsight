from decimal import Decimal, ROUND_HALF_UP

from src.models import LineItem, quantize_money


def compute_taxable_subtotal(items: list[LineItem]) -> Decimal:
    total = Decimal("0.00")
    for item in items:
        if not item.tax_exempt:
            total += item.subtotal
    return quantize_money(total)


def compute_split_tax(
    taxable_amount: Decimal,
    rates: dict[str, Decimal],
) -> dict[str, Decimal]:
    """Compute per-jurisdiction tax using Decimal rounding so total matches sum of rounded parts."""
    breakdown: dict[str, Decimal] = {}
    for jurisdiction, rate in rates.items():
        raw = taxable_amount * rate
        breakdown[jurisdiction] = raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return breakdown


def total_tax_from_breakdown(breakdown: dict[str, Decimal]) -> Decimal:
    return quantize_money(sum(breakdown.values(), Decimal("0.00")))


def convert_currency(
    amount: Decimal,
    rate: Decimal,
    *,
    inverse: bool = False,
) -> Decimal:
    """Convert currency symmetrically with ROUND_HALF_UP at 2 decimals."""
    if rate <= Decimal("0"):
        raise ValueError("FX rate must be positive")
    converted = (amount / rate) if inverse else (amount * rate)
    return converted.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
