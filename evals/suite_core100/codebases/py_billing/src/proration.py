import calendar
from datetime import date
from decimal import Decimal

from src.models import Subscription, quantize_money


def days_in_period_inclusive(start: date, end: date) -> int:
    if end < start:
        raise ValueError("period_end must be >= period_start")
    return (end - start).days + 1


def days_in_year(year: int) -> int:
    return 366 if calendar.isleap(year) else 365


def prorate_annual_amount(amount: Decimal, start: date, end: date) -> Decimal:
    """Prorate an annual charge across [start, end] inclusive, accounting for leap years."""
    total_days = days_in_period_inclusive(start, end)
    year_days = days_in_year(start.year)
    return quantize_money(amount * Decimal(total_days) / Decimal(year_days))


def compute_mid_cycle_upgrade_balance(
    old_sub: Subscription,
    new_plan_price: Decimal,
    change_date: date,
) -> Decimal:
    """Compute net amount owed when upgrading mid-cycle on change_date (inclusive)."""
    total_days = days_in_period_inclusive(old_sub.period_start, old_sub.period_end)
    remaining_days = days_in_period_inclusive(change_date, old_sub.period_end)
    fraction = Decimal(remaining_days) / Decimal(total_days)
    unused_credit = quantize_money(old_sub.plan_price * fraction)
    new_charge = quantize_money(new_plan_price * fraction)
    return quantize_money(new_charge - unused_credit)
