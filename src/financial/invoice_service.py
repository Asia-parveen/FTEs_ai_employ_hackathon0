"""Invoice Service - TASK-009a

Handles invoice generation, management, status transitions, reminders,
and vault file persistence.
"""

import json
import logging
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.financial import (
    Invoice,
    InvoiceStatus,
    LineItem,
    InvalidTransitionError,
)

logger = logging.getLogger(__name__)

# Status folder mapping
STATUS_FOLDERS = {
    InvoiceStatus.DRAFT: "draft",
    InvoiceStatus.SENT: "sent",
    InvoiceStatus.PAID: "paid",
    InvoiceStatus.OVERDUE: "overdue",
    InvoiceStatus.CANCELLED: "cancelled",
    InvoiceStatus.DISPUTED: "disputed",
}


class InvoiceService:
    """Manages the complete invoice lifecycle.

    Responsibilities:
    - Create and validate invoices
    - Process status transitions (draft -> sent -> paid/overdue)
    - Send reminders for overdue invoices
    - Persist invoices to vault as JSON files
    - Query invoices by status, client, date range
    """

    def __init__(self, vault_path: Path, config: Optional[dict] = None):
        self.vault_path = vault_path
        self.invoices_root = vault_path / "financials" / "invoices"
        self.config = config or {}
        self._default_currency = self.config.get("default_currency", "USD")
        self._default_terms = self.config.get("default_payment_terms", "Net 30")
        self._tax_rate = Decimal(str(self.config.get("tax_rate", "0.0")))
        self._reminder_days = self.config.get("overdue_reminder_days", [7, 14, 30])

    def create_invoice(
        self,
        client_id: str,
        client_name: str,
        line_items: list[dict],
        due_date: date,
        currency: str | None = None,
        payment_terms: str | None = None,
        notes: str = "",
    ) -> Invoice:
        """Create a new draft invoice with line items.

        Args:
            client_id: Unique client identifier
            client_name: Client display name
            line_items: List of dicts with description, quantity, unit_price
            due_date: Payment due date
            currency: Currency code (defaults to config)
            payment_terms: Payment terms (defaults to config)
            notes: Additional notes

        Returns:
            Created Invoice in DRAFT status

        Raises:
            ValidationError: If invoice data is invalid
        """
        items = []
        for i, li in enumerate(line_items):
            items.append(
                LineItem(
                    item_id=f"LI-{i + 1:03d}",
                    description=li["description"],
                    quantity=li["quantity"],
                    unit_price=Decimal(str(li["unit_price"])),
                )
            )

        subtotal = sum(item.total_amount for item in items)
        tax_amount = (subtotal * self._tax_rate).quantize(Decimal("0.01"))
        total_amount = subtotal + tax_amount

        invoice = Invoice(
            client_id=client_id,
            client_name=client_name,
            amount=subtotal,
            currency=currency or self._default_currency,
            due_date=due_date,
            issue_date=date.today(),
            line_items=items,
            payment_terms=payment_terms or self._default_terms,
            tax_amount=tax_amount,
            total_amount=total_amount,
            notes=notes,
        )

        errors = invoice.validate()
        if errors:
            raise ValueError(f"Invoice validation failed: {'; '.join(errors)}")

        # Persist to vault
        file_path = invoice.save_to_vault(self.vault_path)
        logger.info(f"Created invoice {invoice.invoice_id} for {client_name} -> {file_path}")

        return invoice

    def send_invoice(self, invoice_id: str) -> Invoice:
        """Transition invoice from DRAFT to SENT."""
        invoice = self.get_invoice(invoice_id)
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")

        old_path = self._get_invoice_path(invoice_id, invoice.status)
        invoice.transition_to(InvoiceStatus.SENT)

        # Move file from draft/ to sent/
        self._move_invoice_file(invoice, old_path)
        logger.info(f"Sent invoice {invoice_id}")
        return invoice

    def mark_paid(self, invoice_id: str, payment_reference: str = "") -> Invoice:
        """Transition invoice to PAID status."""
        invoice = self.get_invoice(invoice_id)
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")

        old_path = self._get_invoice_path(invoice_id, invoice.status)
        invoice.transition_to(InvoiceStatus.PAID)
        invoice.payment_reference = payment_reference

        self._move_invoice_file(invoice, old_path)
        logger.info(f"Marked invoice {invoice_id} as paid (ref: {payment_reference})")
        return invoice

    def cancel_invoice(self, invoice_id: str, reason: str = "") -> Invoice:
        """Cancel an invoice."""
        invoice = self.get_invoice(invoice_id)
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")

        old_path = self._get_invoice_path(invoice_id, invoice.status)
        invoice.transition_to(InvoiceStatus.CANCELLED)
        if reason:
            invoice.notes = f"{invoice.notes}\nCancellation reason: {reason}".strip()

        self._move_invoice_file(invoice, old_path)
        logger.info(f"Cancelled invoice {invoice_id}: {reason}")
        return invoice

    def check_overdue_invoices(self) -> list[Invoice]:
        """Scan sent invoices and mark overdue ones. Returns list of newly overdue invoices."""
        newly_overdue = []
        sent_dir = self.invoices_root / "sent"
        if not sent_dir.exists():
            return newly_overdue

        for file_path in sent_dir.glob("*.json"):
            invoice = Invoice.load_from_vault(file_path)
            if invoice.is_overdue():
                old_path = file_path
                invoice.transition_to(InvoiceStatus.OVERDUE)
                self._move_invoice_file(invoice, old_path)
                newly_overdue.append(invoice)
                logger.warning(f"Invoice {invoice.invoice_id} is now overdue (due: {invoice.due_date})")

        return newly_overdue

    def get_reminders_due(self) -> list[tuple[Invoice, int]]:
        """Get overdue invoices that need reminders sent.

        Returns:
            List of (invoice, days_overdue) tuples for invoices needing reminders
        """
        reminders = []
        overdue_dir = self.invoices_root / "overdue"
        if not overdue_dir.exists():
            return reminders

        today = date.today()
        for file_path in overdue_dir.glob("*.json"):
            invoice = Invoice.load_from_vault(file_path)
            days_overdue = (today - invoice.due_date).days

            # Check if a reminder is due based on configured intervals
            for reminder_day in sorted(self._reminder_days):
                if days_overdue >= reminder_day:
                    last_sent = invoice.last_reminder_sent
                    if last_sent is None or (datetime.now() - last_sent).days >= reminder_day:
                        reminders.append((invoice, days_overdue))
                        break

        return reminders

    def record_reminder_sent(self, invoice_id: str) -> None:
        """Record that a reminder was sent for an overdue invoice."""
        invoice = self.get_invoice(invoice_id)
        if invoice:
            invoice.last_reminder_sent = datetime.now()
            invoice.save_to_vault(self.vault_path)

    def get_invoice(self, invoice_id: str) -> Optional[Invoice]:
        """Find an invoice by ID across all status directories."""
        for status in InvoiceStatus:
            file_path = self.invoices_root / status.value / f"{invoice_id}.json"
            if file_path.exists():
                return Invoice.load_from_vault(file_path)
        return None

    def list_invoices(
        self,
        status: Optional[InvoiceStatus] = None,
        client_id: Optional[str] = None,
    ) -> list[Invoice]:
        """List invoices with optional filters."""
        invoices = []
        statuses = [status] if status else list(InvoiceStatus)

        for s in statuses:
            status_dir = self.invoices_root / s.value
            if not status_dir.exists():
                continue
            for file_path in status_dir.glob("*.json"):
                invoice = Invoice.load_from_vault(file_path)
                if client_id and invoice.client_id != client_id:
                    continue
                invoices.append(invoice)

        return sorted(invoices, key=lambda i: i.created_at, reverse=True)

    def get_outstanding_total(self, client_id: Optional[str] = None) -> Decimal:
        """Calculate total outstanding (sent + overdue) amount."""
        total = Decimal("0.00")
        for status in [InvoiceStatus.SENT, InvoiceStatus.OVERDUE]:
            for invoice in self.list_invoices(status=status, client_id=client_id):
                total += invoice.total_amount
        return total

    def _get_invoice_path(self, invoice_id: str, status: InvoiceStatus) -> Path:
        return self.invoices_root / status.value / f"{invoice_id}.json"

    def _move_invoice_file(self, invoice: Invoice, old_path: Path) -> None:
        """Move invoice file to new status directory and remove old file."""
        new_path = invoice.save_to_vault(self.vault_path)
        if old_path.exists() and old_path != new_path:
            old_path.unlink()
        logger.debug(f"Moved {invoice.invoice_id}: {old_path} -> {new_path}")
