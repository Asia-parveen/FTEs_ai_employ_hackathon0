"""Reconciliation Service - TASK-009d

Handles financial reconciliation between vault records and Odoo ERP,
generates daily/monthly reconciliation reports.
"""

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.financial import Invoice, InvoiceStatus, Payment, PaymentStatus

logger = logging.getLogger(__name__)


class ReconciliationResult:
    """Result of a reconciliation run."""

    def __init__(self, period: str, run_date: date):
        self.period = period
        self.run_date = run_date
        self.matched_invoices: list[str] = []
        self.unmatched_invoices: list[str] = []
        self.matched_payments: list[str] = []
        self.unmatched_payments: list[str] = []
        self.discrepancies: list[dict] = []
        self.total_invoiced: Decimal = Decimal("0.00")
        self.total_paid: Decimal = Decimal("0.00")
        self.total_outstanding: Decimal = Decimal("0.00")

    @property
    def is_balanced(self) -> bool:
        return len(self.discrepancies) == 0 and len(self.unmatched_invoices) == 0

    def to_dict(self) -> dict:
        return {
            "period": self.period,
            "run_date": self.run_date.isoformat(),
            "is_balanced": self.is_balanced,
            "matched_invoices": len(self.matched_invoices),
            "unmatched_invoices": self.unmatched_invoices,
            "matched_payments": len(self.matched_payments),
            "unmatched_payments": self.unmatched_payments,
            "discrepancies": self.discrepancies,
            "total_invoiced": str(self.total_invoiced),
            "total_paid": str(self.total_paid),
            "total_outstanding": str(self.total_outstanding),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


class ReconciliationService:
    """Performs financial reconciliation between invoices and payments.

    Responsibilities:
    - Match payments to invoices
    - Identify discrepancies
    - Generate daily and monthly reports
    - Flag unmatched transactions
    """

    def __init__(self, vault_path: Path):
        self.vault_path = vault_path
        self.invoices_root = vault_path / "financials" / "invoices"
        self.payments_root = vault_path / "financials" / "payments"
        self.recon_root = vault_path / "financials" / "reconciliation"

    def run_daily_reconciliation(self, target_date: Optional[date] = None) -> ReconciliationResult:
        """Run daily reconciliation matching payments against invoices.

        Args:
            target_date: Date to reconcile (defaults to today)

        Returns:
            ReconciliationResult with matched/unmatched items and discrepancies
        """
        target_date = target_date or date.today()
        result = ReconciliationResult(
            period=f"daily-{target_date.isoformat()}", run_date=target_date
        )

        # Load all paid invoices and completed payments
        paid_invoices = self._load_invoices_by_status(InvoiceStatus.PAID)
        completed_payments = self._load_payments_by_status(PaymentStatus.COMPLETED)

        # Build a map of invoice_id -> payments
        payment_by_invoice: dict[str, list[Payment]] = {}
        for payment in completed_payments:
            payment_by_invoice.setdefault(payment.invoice_id, []).append(payment)

        # Match invoices to payments
        for invoice in paid_invoices:
            result.total_invoiced += invoice.total_amount
            payments = payment_by_invoice.pop(invoice.invoice_id, [])

            if not payments:
                result.unmatched_invoices.append(invoice.invoice_id)
                continue

            total_paid_for_invoice = sum(p.amount for p in payments)

            if abs(total_paid_for_invoice - invoice.total_amount) <= Decimal("0.01"):
                result.matched_invoices.append(invoice.invoice_id)
                for p in payments:
                    result.matched_payments.append(p.payment_id)
                    result.total_paid += p.amount
            else:
                result.discrepancies.append({
                    "invoice_id": invoice.invoice_id,
                    "invoice_amount": str(invoice.total_amount),
                    "paid_amount": str(total_paid_for_invoice),
                    "difference": str(invoice.total_amount - total_paid_for_invoice),
                    "payment_ids": [p.payment_id for p in payments],
                })
                for p in payments:
                    result.total_paid += p.amount

        # Any remaining payments without matching paid invoices
        for invoice_id, payments in payment_by_invoice.items():
            for p in payments:
                result.unmatched_payments.append(p.payment_id)
                result.total_paid += p.amount

        # Calculate outstanding
        for status in [InvoiceStatus.SENT, InvoiceStatus.OVERDUE]:
            for invoice in self._load_invoices_by_status(status):
                result.total_outstanding += invoice.total_amount

        # Save report
        self._save_report(result, "daily")

        logger.info(
            f"Daily reconciliation {target_date}: "
            f"{len(result.matched_invoices)} matched, "
            f"{len(result.discrepancies)} discrepancies, "
            f"outstanding: {result.total_outstanding}"
        )

        return result

    def run_monthly_reconciliation(
        self, year: int, month: int
    ) -> ReconciliationResult:
        """Run monthly reconciliation summary."""
        result = ReconciliationResult(
            period=f"monthly-{year}-{month:02d}", run_date=date.today()
        )

        # Aggregate all invoices and payments for the month
        all_invoices = []
        for status in InvoiceStatus:
            all_invoices.extend(self._load_invoices_by_status(status))

        all_payments = []
        for status in PaymentStatus:
            all_payments.extend(self._load_payments_by_status(status))

        # Filter by month (based on created_at)
        month_invoices = [
            inv for inv in all_invoices
            if inv.created_at.year == year and inv.created_at.month == month
        ]
        month_payments = [
            pay for pay in all_payments
            if pay.created_at.year == year and pay.created_at.month == month
        ]

        result.total_invoiced = sum(
            (inv.total_amount for inv in month_invoices), Decimal("0.00")
        )
        result.total_paid = sum(
            (
                pay.amount
                for pay in month_payments
                if pay.status == PaymentStatus.COMPLETED
            ),
            Decimal("0.00"),
        )
        result.total_outstanding = result.total_invoiced - result.total_paid

        # Save report
        self._save_report(result, "monthly")

        logger.info(
            f"Monthly reconciliation {year}-{month:02d}: "
            f"invoiced={result.total_invoiced}, paid={result.total_paid}, "
            f"outstanding={result.total_outstanding}"
        )

        return result

    def _load_invoices_by_status(self, status: InvoiceStatus) -> list[Invoice]:
        """Load all invoices from a specific status directory."""
        status_dir = self.invoices_root / status.value
        if not status_dir.exists():
            return []
        invoices = []
        for file_path in status_dir.glob("*.json"):
            try:
                invoices.append(Invoice.load_from_vault(file_path))
            except (json.JSONDecodeError, KeyError) as e:
                logger.error(f"Failed to load invoice {file_path}: {e}")
        return invoices

    def _load_payments_by_status(self, status: PaymentStatus) -> list[Payment]:
        """Load all payments from a specific status directory."""
        status_dir = self.payments_root / status.value
        if not status_dir.exists():
            return []
        payments = []
        for file_path in status_dir.glob("*.json"):
            try:
                payments.append(Payment.load_from_vault(file_path))
            except (json.JSONDecodeError, KeyError) as e:
                logger.error(f"Failed to load payment {file_path}: {e}")
        return payments

    def _save_report(self, result: ReconciliationResult, report_type: str) -> Path:
        """Save reconciliation report to vault."""
        report_dir = self.recon_root / report_type
        report_dir.mkdir(parents=True, exist_ok=True)
        file_name = f"recon-{result.period}.json"
        file_path = report_dir / file_name
        file_path.write_text(result.to_json(), encoding="utf-8")
        logger.debug(f"Saved reconciliation report: {file_path}")
        return file_path
