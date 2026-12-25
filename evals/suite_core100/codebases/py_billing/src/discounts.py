from decimal import Decimal

from src.models import Coupon, quantize_money


def apply_single_coupon(subtotal: Decimal, coupon: Coupon) -> Decimal:
    discount = Decimal("0.00")
    if coupon.percent_off is not None:
        discount += subtotal * (coupon.percent_off / Decimal("100"))
    if coupon.amount_off is not None:
        discount += coupon.amount_off
    if coupon.max_discount is not None:
        discount = min(discount, coupon.max_discount)
    return quantize_money(min(discount, subtotal))


def apply_stacked_coupons(
    subtotal: Decimal,
    coupons: list[Coupon],
    *,
    global_cap_ratio: Decimal = Decimal("0.50"),
) -> Decimal:
    """Apply coupons sequentially respecting stackability and capping total discount."""
    remaining = quantize_money(subtotal)
    total_discount = Decimal("0.00")
    non_stackable_used = False

    for coupon in coupons:
        if not coupon.stackable:
            if non_stackable_used or total_discount > Decimal("0.00"):
                continue
            non_stackable_used = True
        step_discount = apply_single_coupon(remaining, coupon)
        total_discount += step_discount
        remaining = quantize_money(remaining - step_discount)

    max_allowed = quantize_money(subtotal * global_cap_ratio)
    return quantize_money(min(total_discount, max_allowed))


def compute_tiered_price(
    quantity: int,
    tiers: list[tuple[int, Decimal]],
) -> Decimal:
    """Compute progressive tiered volume pricing.

    Each tier is (upper_bound_inclusive, unit_price). The last tier may have a large bound.
    """
    if quantity <= 0:
        return Decimal("0.00")
    sorted_tiers = sorted(tiers, key=lambda t: t[0])
    remaining = quantity
    prev_bound = 0
    total = Decimal("0.00")

    for bound, unit_price in sorted_tiers:
        if remaining <= 0:
            break
        capacity = bound - prev_bound
        billable = min(remaining, capacity)
        total += Decimal(billable) * unit_price
        remaining -= billable
        prev_bound = bound

    if remaining > 0 and sorted_tiers:
        total += Decimal(remaining) * sorted_tiers[-1][1]
    return quantize_money(total)
