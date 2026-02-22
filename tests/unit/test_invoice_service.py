"""Unit tests for Invoice Service."""

import pytest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from src.financial.invoice_service import InvoiceService
from src.models.financial import InvoiceStatus


@pytest.fixture
def vault_path(tmp_path):
    """Create a vault directory with required structure."""
    for status in ["draft", "sent", "paid", "overdue", "cancelled", "disputed"]:
        (tmp_path / "financials" / "invoices" / status).mkdir(parents=True)
    return tmp_path


@pytest.fixture
def service(vault_path):
    return InvoiceService(vault_path, config={
        "default_currency": "USD",
        "default_payment_terms": "Net 30",
        "tax_rate": "0.10",
        "overdue_reminder_days": [7, 14, 30],
    })


@pytest.fixture
def sample_line_items():
    return [
        {"description": "Consulting", "quantity": 10, "unit_price": "150.00"},
        {"description": "Support", "quantity": 5, "unit_price": "50.00"},
    ]


class TestInvoiceService:
    def test_create_invoice(self, service, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        assert invoice.status == InvoiceStatus.DRAFT
        assert invoice.client_id == "CLI-001"
        assert invoice.amount == Decimal("1750.00")  # 10*150 + 5*50
        assert invoice.tax_amount == Decimal("175.00")  # 10% tax
        assert invoice.total_amount == Decimal("1925.00")
        assert invoice.currency == "USD"
        assert len(invoice.line_items) == 2

    def test_create_invoice_persisted_to_vault(self, service, vault_path, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        file_path = vault_path / "financials" / "invoices" / "draft" / f"{invoice.invoice_id}.json"
        assert file_path.exists()

    def test_send_invoice(self, service, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        sent = service.send_invoice(invoice.invoice_id)
        assert sent.status == InvoiceStatus.SENT

    def test_send_invoice_moves_file(self, service, vault_path, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        service.send_invoice(invoice.invoice_id)
        draft_path = vault_path / "financials" / "invoices" / "draft" / f"{invoice.invoice_id}.json"
        sent_path = vault_path / "financials" / "invoices" / "sent" / f"{invoice.invoice_id}.json"
        assert not draft_path.exists()
        assert sent_path.exists()

    def test_mark_paid(self, service, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        service.send_invoice(invoice.invoice_id)
        paid = service.mark_paid(invoice.invoice_id, payment_reference="PAY-123")
        assert paid.status == InvoiceStatus.PAID
        assert paid.payment_reference == "PAY-123"

    def test_cancel_invoice(self, service, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        cancelled = service.cancel_invoice(invoice.invoice_id, reason="Client request")
        assert cancelled.status == InvoiceStatus.CANCELLED
        assert "Client request" in cancelled.notes

    def test_check_overdue_invoices(self, service, vault_path, sample_line_items):
        # Create an invoice with a future due date first (passes validation)
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=1),
        )
        service.send_invoice(invoice.invoice_id)

        # Now manually adjust the due_date in the saved file to simulate overdue
        sent_path = vault_path / "financials" / "invoices" / "sent" / f"{invoice.invoice_id}.json"
        import json
        data = json.loads(sent_path.read_text(encoding="utf-8"))
        data["due_date"] = (date.today() - timedelta(days=5)).isoformat()
        sent_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

        overdue = service.check_overdue_invoices()
        assert len(overdue) == 1
        assert overdue[0].invoice_id == invoice.invoice_id
        assert overdue[0].status == InvoiceStatus.OVERDUE

    def test_get_invoice_by_id(self, service, sample_line_items):
        invoice = service.create_invoice(
            client_id="CLI-001",
            client_name="Acme Corp",
            line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        found = service.get_invoice(invoice.invoice_id)
        assert found is not None
        assert found.invoice_id == invoice.invoice_id

    def test_get_nonexistent_invoice(self, service):
        found = service.get_invoice("INV-nonexistent")
        assert found is None

    def test_list_invoices_by_status(self, service, sample_line_items):
        inv1 = service.create_invoice(
            client_id="CLI-001", client_name="Acme", line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        inv2 = service.create_invoice(
            client_id="CLI-002", client_name="Beta", line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        service.send_invoice(inv2.invoice_id)

        drafts = service.list_invoices(status=InvoiceStatus.DRAFT)
        assert len(drafts) == 1
        assert drafts[0].invoice_id == inv1.invoice_id

        sent = service.list_invoices(status=InvoiceStatus.SENT)
        assert len(sent) == 1
        assert sent[0].invoice_id == inv2.invoice_id

    def test_list_invoices_by_client(self, service, sample_line_items):
        service.create_invoice(
            client_id="CLI-001", client_name="Acme", line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        service.create_invoice(
            client_id="CLI-002", client_name="Beta", line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        result = service.list_invoices(client_id="CLI-001")
        assert len(result) == 1
        assert result[0].client_id == "CLI-001"

    def test_outstanding_total(self, service, sample_line_items):
        inv = service.create_invoice(
            client_id="CLI-001", client_name="Acme", line_items=sample_line_items,
            due_date=date.today() + timedelta(days=30),
        )
        service.send_invoice(inv.invoice_id)
        total = service.get_outstanding_total()
        assert total == inv.total_amount

    def test_send_nonexistent_raises(self, service):
        with pytest.raises(ValueError, match="not found"):
            service.send_invoice("INV-nonexistent")

    def test_invalid_line_items_raises(self, service):
        with pytest.raises(ValueError, match="validation failed"):
            service.create_invoice(
                client_id="CLI-001",
                client_name="Acme",
                line_items=[{"description": "Bad", "quantity": -1, "unit_price": "10.00"}],
                due_date=date.today() + timedelta(days=30),
            )
