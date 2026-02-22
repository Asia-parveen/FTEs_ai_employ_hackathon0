"""Unit tests for Payment Service."""

import pytest
from datetime import date, timedelta
from decimal import Decimal

from src.financial.payment_service import PaymentService, PaymentGateway
from src.models.financial import PaymentMethod, PaymentStatus


@pytest.fixture
def vault_path(tmp_path):
    for status in ["pending", "processing", "completed", "failed", "refunded", "cancelled"]:
        (tmp_path / "financials" / "payments" / status).mkdir(parents=True)
    return tmp_path


@pytest.fixture
def service(vault_path):
    gateway = PaymentGateway()  # Dry-run mode
    return PaymentService(vault_path, gateway=gateway)


class TestPaymentService:
    def test_create_payment(self, service):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        assert payment.status == PaymentStatus.PENDING
        assert payment.amount == Decimal("500.00")
        assert payment.payment_id.startswith("PAY-")

    def test_create_payment_persisted(self, service, vault_path):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        file_path = vault_path / "financials" / "payments" / "pending" / f"{payment.payment_id}.json"
        assert file_path.exists()

    def test_process_payment_dry_run(self, service):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        processed = service.process_payment(payment.payment_id)
        assert processed.status == PaymentStatus.COMPLETED
        assert processed.transaction_id.startswith("TXN-DRY-")
        assert processed.fee_amount > Decimal("0")
        assert processed.net_amount == processed.amount - processed.fee_amount

    def test_process_payment_moves_files(self, service, vault_path):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        service.process_payment(payment.payment_id)
        pending_path = vault_path / "financials" / "payments" / "pending" / f"{payment.payment_id}.json"
        completed_path = vault_path / "financials" / "payments" / "completed" / f"{payment.payment_id}.json"
        assert not pending_path.exists()
        assert completed_path.exists()

    def test_refund_payment(self, service):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        service.process_payment(payment.payment_id)
        refunded = service.refund_payment(payment.payment_id, reason="Customer request")
        assert refunded.status == PaymentStatus.REFUNDED
        assert refunded.refund_reason == "Customer request"

    def test_refund_non_completed_raises(self, service):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        with pytest.raises(ValueError, match="Can only refund completed"):
            service.refund_payment(payment.payment_id)

    def test_get_payment(self, service):
        payment = service.create_payment(
            invoice_id="INV-001",
            client_id="CLI-001",
            amount=Decimal("500.00"),
            currency="USD",
            method=PaymentMethod.CREDIT_CARD,
        )
        found = service.get_payment(payment.payment_id)
        assert found is not None
        assert found.payment_id == payment.payment_id

    def test_list_payments_by_status(self, service):
        p1 = service.create_payment(
            invoice_id="INV-001", client_id="CLI-001",
            amount=Decimal("100.00"), currency="USD", method=PaymentMethod.CREDIT_CARD,
        )
        p2 = service.create_payment(
            invoice_id="INV-002", client_id="CLI-002",
            amount=Decimal("200.00"), currency="USD", method=PaymentMethod.BANK_TRANSFER,
        )
        service.process_payment(p2.payment_id)

        pending = service.list_payments(status=PaymentStatus.PENDING)
        assert len(pending) == 1
        assert pending[0].payment_id == p1.payment_id

        completed = service.list_payments(status=PaymentStatus.COMPLETED)
        assert len(completed) == 1
        assert completed[0].payment_id == p2.payment_id

    def test_list_payments_by_invoice(self, service):
        service.create_payment(
            invoice_id="INV-001", client_id="CLI-001",
            amount=Decimal("100.00"), currency="USD", method=PaymentMethod.CREDIT_CARD,
        )
        service.create_payment(
            invoice_id="INV-002", client_id="CLI-002",
            amount=Decimal("200.00"), currency="USD", method=PaymentMethod.CREDIT_CARD,
        )
        result = service.list_payments(invoice_id="INV-001")
        assert len(result) == 1
        assert result[0].invoice_id == "INV-001"

    def test_total_collected(self, service):
        p1 = service.create_payment(
            invoice_id="INV-001", client_id="CLI-001",
            amount=Decimal("500.00"), currency="USD", method=PaymentMethod.CREDIT_CARD,
        )
        p2 = service.create_payment(
            invoice_id="INV-002", client_id="CLI-002",
            amount=Decimal("300.00"), currency="USD", method=PaymentMethod.CREDIT_CARD,
        )
        service.process_payment(p1.payment_id)
        service.process_payment(p2.payment_id)
        total = service.get_total_collected()
        assert total > Decimal("0")

    def test_invalid_amount_raises(self, service):
        with pytest.raises(ValueError, match="validation failed"):
            service.create_payment(
                invoice_id="INV-001", client_id="CLI-001",
                amount=Decimal("-100.00"), currency="USD",
                method=PaymentMethod.CREDIT_CARD,
            )

    def test_process_nonexistent_raises(self, service):
        with pytest.raises(ValueError, match="not found"):
            service.process_payment("PAY-nonexistent")
