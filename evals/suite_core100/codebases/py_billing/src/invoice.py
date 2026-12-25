from decimal import Decimal

from src.discounts import apply_stacked_coupons
from src.models import Coupon, InvoiceResult, LineItem, quantize_money
from src.tax import compute_split_tax, compute_taxable_subtotal, total_tax_from_breakdown


def build_invoice(
    items: list[LineItem],
    tax_rates: dict[str, Decimal],
    coupons: list[Coupon] | None = None,
    *,
    global_cap_ratio: Decimal = Decimal("0.50"),
    currency: str = "USD",
) -> InvoiceResult:
    subtotal = quantize_money(sum((item.subtotal for item in items), Decimal("0.00")))
    discount_total = apply_stacked_coupons(
        subtotal,
        coupons or [],
        global_cap_ratio=global_cap_ratio,
    )

    raw_taxable = compute_taxable_subtotal(items)
    if subtotal > Decimal("0.00"):
        taxable_share = raw_taxable / subtotal
        discount_on_taxable = quantize_money(discount_total * taxable_share)
    else:
        discount_on_taxable = Decimal("0.00")

    taxable_after_discount = quantize_money(max(Decimal("0.00"), raw_taxable - discount_on_taxable))
    breakdown = compute_split_tax(taxable_after_discount, tax_rates)
    tax_total = total_tax_from_breakdown(breakdown)
    grand_total = quantize_money(subtotal - discount_total + tax_total)

    return InvoiceResult(
        subtotal=subtotal,
        discount_total=discount_total,
        taxable_subtotal=taxable_after_discount,
        tax_total=tax_total,
        grand_total=grand_total,
        currency=currency,
        tax_breakdown=breakdown,
    )
