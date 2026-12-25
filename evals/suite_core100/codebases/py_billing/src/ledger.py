from decimal import Decimal

from src.models import CreditNote, quantize_money


class BillingLedger:
    def __init__(self) -> None:
        self._applied_notes: set[str] = set()
        self._refunded_by_invoice: dict[str, Decimal] = {}
        self._payments_by_key: dict[str, Decimal] = {}

    def apply_credit_note(self, invoice_total: Decimal, note: CreditNote) -> Decimal:
        """Apply a credit note once; raise ValueError on duplicate application."""
        if note.note_id in self._applied_notes:
            raise ValueError(f"Credit note {note.note_id} already applied")
        self._applied_notes.add(note.note_id)
        remaining = max(Decimal("0.00"), invoice_total - note.amount)
        return quantize_money(remaining)

    def record_refund(
        self,
        invoice_id: str,
        paid_total: Decimal,
        refund_amount: Decimal,
    ) -> Decimal:
        """Record a partial or full refund without exceeding paid_total."""
        if refund_amount <= Decimal("0.00"):
            raise ValueError("Refund amount must be positive")
        already_refunded = self._refunded_by_invoice.get(invoice_id, Decimal("0.00"))
        if already_refunded + refund_amount > paid_total:
            raise ValueError("Refund exceeds paid invoice total")
        new_total = quantize_money(already_refunded + refund_amount)
        self._refunded_by_invoice[invoice_id] = new_total
        return new_total

    def record_payment(
        self,
        tenant_id: str,
        idempotency_key: str,
        amount: Decimal,
    ) -> tuple[bool, Decimal]:
        """Record a payment scoped to (tenant_id, idempotency_key).

        Returns (is_new, recorded_amount).
        """
        scoped_key = f"{tenant_id}:{idempotency_key}"
        if scoped_key in self._payments_by_key:
            return False, self._payments_by_key[scoped_key]
        quantized = quantize_money(amount)
        self._payments_by_key[scoped_key] = quantized
        return True, quantized
