"""Payment Service - TASK-009b

Handles payment processing, gateway integration, refunds,
and vault file persistence.
"""

import json
import logging
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.financial import (
    Payment,
    PaymentMethod,
    PaymentStatus,
    InvalidTransitionError,
)

logger = logging.getLogger(__name__)


class PaymentGatewayError(Exception):
    """Raised when payment gateway operations fail."""


class PaymentGateway:
    """Abstract payment gateway interface.

    Subclass this for specific gateway implementations (Stripe, PayPal, etc.).
    Default implementation is a dry-run/test gateway.
    """

    def __init__(self, api_url: str = "", api_key: str = ""):
        self.api_url = api_url
        self.api_key = api_key
        self._is_live = bool(api_url and api_key)

    def process_payment(
        self, amount: Decimal, currency: str, method: PaymentMethod, reference: str
    ) -> dict:
        """Process a payment through the gateway.

        Returns:
            dict with 'transaction_id', 'status', 'fee_amount', 'gateway_response'
        """
        if not self._is_live:
            # Dry-run mode - simulate successful payment
            logger.info(f"[DRY-RUN] Processing payment: {amount} {currency} via {method.value}")
            return {
                "transaction_id": f"TXN-DRY-{reference}",
                "status": "completed",
                "fee_amount": str((amount * Decimal("0.029") + Decimal("0.30")).quantize(Decimal("0.01"))),
                "gateway_response": "dry_run_success",
            }
        # Live gateway call would go here
        raise PaymentGatewayError("Live payment processing not configured")

    def refund_payment(self, transaction_id: str, amount: Decimal) -> dict:
        """Process a refund through the gateway."""
        if not self._is_live:
            logger.info(f"[DRY-RUN] Refunding {amount} for transaction {transaction_id}")
            return {
                "refund_id": f"REF-DRY-{transaction_id}",
                "status": "refunded",
                "gateway_response": "dry_run_refund_success",
            }
        raise PaymentGatewayError("Live refund processing not configured")


class PaymentService:
    """Manages payment processing lifecycle.

    Responsibilities:
    - Process payments against invoices
    - Handle payment status transitions
    - Integrate with payment gateway
    - Track fees and net amounts
    - Handle refunds
    - Persist payment records to vault
    """

    def __init__(self, vault_path: Path, gateway: Optional[PaymentGateway] = None):
        self.vault_path = vault_path
        self.payments_root = vault_path / "financials" / "payments"
        self.gateway = gateway or PaymentGateway()

    def create_payment(
        self,
        invoice_id: str,
        client_id: str,
        amount: Decimal,
        currency: str,
        method: PaymentMethod,
    ) -> Payment:
        """Create a new pending payment record.

        Args:
            invoice_id: Associated invoice ID
            client_id: Client identifier
            amount: Payment amount
            currency: Currency code
            method: Payment method

        Returns:
            Payment in PENDING status
        """
        payment = Payment(
            invoice_id=invoice_id,
            client_id=client_id,
            amount=amount,
            currency=currency,
            method=method,
        )

        errors = payment.validate()
        if errors:
            raise ValueError(f"Payment validation failed: {'; '.join(errors)}")

        file_path = payment.save_to_vault(self.vault_path)
        logger.info(
            f"Created payment {payment.payment_id} for invoice {invoice_id} "
            f"({amount} {currency}) -> {file_path}"
        )
        return payment

    def process_payment(self, payment_id: str) -> Payment:
        """Process a pending payment through the gateway.

        Transitions: PENDING -> PROCESSING -> COMPLETED or FAILED
        """
        payment = self.get_payment(payment_id)
        if not payment:
            raise ValueError(f"Payment {payment_id} not found")

        # Transition to PROCESSING
        old_path = self._get_payment_path(payment_id, payment.status)
        payment.transition_to(PaymentStatus.PROCESSING)
        self._move_payment_file(payment, old_path)

        # Call gateway
        try:
            result = self.gateway.process_payment(
                amount=payment.amount,
                currency=payment.currency,
                method=payment.method,
                reference=payment.payment_id,
            )

            old_path = self._get_payment_path(payment_id, payment.status)
            payment.transaction_id = result["transaction_id"]
            payment.gateway_response = result["gateway_response"]
            payment.fee_amount = Decimal(str(result.get("fee_amount", "0.00")))
            payment.net_amount = payment.amount - payment.fee_amount
            payment.processed_by = "payment_gateway"

            if result["status"] == "completed":
                payment.transition_to(PaymentStatus.COMPLETED)
            else:
                payment.transition_to(PaymentStatus.FAILED)

            self._move_payment_file(payment, old_path)
            logger.info(
                f"Payment {payment_id} processed: {payment.status.value} "
                f"(txn: {payment.transaction_id})"
            )

        except PaymentGatewayError as e:
            old_path = self._get_payment_path(payment_id, payment.status)
            payment.gateway_response = str(e)
            payment.transition_to(PaymentStatus.FAILED)
            self._move_payment_file(payment, old_path)
            logger.error(f"Payment {payment_id} failed: {e}")

        return payment

    def refund_payment(self, payment_id: str, reason: str = "") -> Payment:
        """Refund a completed payment.

        Transitions: COMPLETED -> REFUNDED
        """
        payment = self.get_payment(payment_id)
        if not payment:
            raise ValueError(f"Payment {payment_id} not found")

        if payment.status != PaymentStatus.COMPLETED:
            raise ValueError(f"Can only refund completed payments (current: {payment.status.value})")

        # Process refund through gateway
        result = self.gateway.refund_payment(payment.transaction_id, payment.amount)

        old_path = self._get_payment_path(payment_id, payment.status)
        payment.refund_reason = reason
        payment.transition_to(PaymentStatus.REFUNDED)
        payment.gateway_response = result.get("gateway_response", "")

        self._move_payment_file(payment, old_path)
        logger.info(f"Refunded payment {payment_id}: {reason}")
        return payment

    def retry_failed_payment(self, payment_id: str) -> Payment:
        """Retry a failed payment by resetting to PENDING."""
        payment = self.get_payment(payment_id)
        if not payment:
            raise ValueError(f"Payment {payment_id} not found")

        if payment.status != PaymentStatus.FAILED:
            raise ValueError(f"Can only retry failed payments (current: {payment.status.value})")

        old_path = self._get_payment_path(payment_id, payment.status)
        payment.transition_to(PaymentStatus.PENDING)
        self._move_payment_file(payment, old_path)
        logger.info(f"Reset payment {payment_id} to pending for retry")

        return self.process_payment(payment_id)

    def get_payment(self, payment_id: str) -> Optional[Payment]:
        """Find a payment by ID across all status directories."""
        for status in PaymentStatus:
            file_path = self.payments_root / status.value / f"{payment_id}.json"
            if file_path.exists():
                return Payment.load_from_vault(file_path)
        return None

    def list_payments(
        self,
        status: Optional[PaymentStatus] = None,
        invoice_id: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> list[Payment]:
        """List payments with optional filters."""
        payments = []
        statuses = [status] if status else list(PaymentStatus)

        for s in statuses:
            status_dir = self.payments_root / s.value
            if not status_dir.exists():
                continue
            for file_path in status_dir.glob("*.json"):
                payment = Payment.load_from_vault(file_path)
                if invoice_id and payment.invoice_id != invoice_id:
                    continue
                if client_id and payment.client_id != client_id:
                    continue
                payments.append(payment)

        return sorted(payments, key=lambda p: p.created_at, reverse=True)

    def get_total_collected(self, client_id: Optional[str] = None) -> Decimal:
        """Calculate total collected payments amount."""
        total = Decimal("0.00")
        for payment in self.list_payments(status=PaymentStatus.COMPLETED, client_id=client_id):
            total += payment.net_amount
        return total

    def get_total_fees(self) -> Decimal:
        """Calculate total processing fees."""
        total = Decimal("0.00")
        for payment in self.list_payments(status=PaymentStatus.COMPLETED):
            total += payment.fee_amount
        return total

    def _get_payment_path(self, payment_id: str, status: PaymentStatus) -> Path:
        return self.payments_root / status.value / f"{payment_id}.json"

    def _move_payment_file(self, payment: Payment, old_path: Path) -> None:
        new_path = payment.save_to_vault(self.vault_path)
        if old_path.exists() and old_path != new_path:
            old_path.unlink()
        logger.debug(f"Moved {payment.payment_id}: {old_path} -> {new_path}")
