from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP


def quantize_money(amount: Decimal) -> Decimal:
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LineItem:
    sku: str
    description: str
    quantity: int
    unit_price: Decimal
    tax_exempt: bool = False
    currency: str = "USD"

    @property
    def subtotal(self) -> Decimal:
        return quantize_money(self.unit_price * Decimal(self.quantity))


@dataclass(frozen=True)
class Coupon:
    code: str
    percent_off: Decimal | None = None
    amount_off: Decimal | None = None
    stackable: bool = True
    max_discount: Decimal | None = None


@dataclass(frozen=True)
class CreditNote:
    note_id: str
    amount: Decimal
    currency: str = "USD"


@dataclass(frozen=True)
class Subscription:
    sub_id: str
    plan_price: Decimal
    period_start: date
    period_end: date
    currency: str = "USD"


@dataclass
class InvoiceResult:
    subtotal: Decimal
    discount_total: Decimal
    taxable_subtotal: Decimal
    tax_total: Decimal
    grand_total: Decimal
    currency: str = "USD"
    tax_breakdown: dict[str, Decimal] = field(default_factory=dict)
