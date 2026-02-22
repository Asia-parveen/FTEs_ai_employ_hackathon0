"""Unit tests for Financial Governance module."""

import pytest
from datetime import date, datetime, timedelta
from decimal import Decimal

from src.governance.financial_governance import (
    FinancialGovernance,
    GovernanceConfig,
)
from src.models.financial import (
    Invoice,
    InvoiceStatus,
    LineItem,
    Payment,
    PaymentMethod,
    PaymentStatus,
)


@pytest.fixture
def vault_path(tmp_path):
    for status in ["draft", "sent", "paid", "overdue", "cancelled"]:
        (tmp_path / "financials" / "invoices" / status).mkdir(parents=True)
    for status in ["pending", "processing", "completed", "failed", "refunded"]:
        (tmp_path / "financials" / "payments" / status).mkdir(parents=True)
    for status in ["pending", "approved", "rejected", "expired"]:
        (tmp_path / "governance" / "approvals" / status).mkdir(parents=True)
    (tmp_path / "audit_logs" / "daily").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def config():
    return GovernanceConfig(
        auto_approve_limit=Decimal("500.00"),
        manager_approve_limit=Decimal("5000.00"),
        ceo_approve_limit=Decimal("50000.00"),
        daily_exposure_limit=Decimal("100000.00"),
        max_single_invoice_amount=Decimal("100000.00"),
        suspicious_amount_threshold=Decimal("10000.00"),
        max_invoices_per_client_per_day=10,
        max_payments_per_hour=50,
    )


@pytest.fixture
def governance(vault_path, config):
    return FinancialGovernance(vault_path, config)


def _make_invoice(amount="100.00", client_id="CLI-001", **kwargs):
    defaults = {
        "client_id": client_id,
        "client_name": "Test Client",
        "amount": Decimal(amount),
        "currency": "USD",
        "due_date": date.today() + timedelta(days=30),
        "issue_date": date.today(),
        "line_items": [LineItem("LI-001", "Service", 1, Decimal(amount))],
        "total_amount": Decimal(amount),
    }
    defaults.update(kwargs)
    return Invoice(**defaults)


def _make_payment(amount="100.00", **kwargs):
    defaults = {
        "invoice_id": "INV-001",
        "client_id": "CLI-001",
        "amount": Decimal(amount),
        "currency": "USD",
        "method": PaymentMethod.CREDIT_CARD,
    }
    defaults.update(kwargs)
    return Payment(**defaults)


class TestApprovalLevels:
    def test_auto_approve_small_amount(self, governance):
        level = governance.determine_approval_level(Decimal("100.00"))
        assert level == "auto"

    def test_auto_approve_at_limit(self, governance):
        level = governance.determine_approval_level(Decimal("500.00"))
        assert level == "auto"

    def test_manager_approve(self, governance):
        level = governance.determine_approval_level(Decimal("1000.00"))
        assert level == "manager"

    def test_ceo_approve(self, governance):
        level = governance.determine_approval_level(Decimal("10000.00"))
        assert level == "ceo"

    def test_board_approve_very_large(self, governance):
        level = governance.determine_approval_level(Decimal("100000.00"))
        assert level == "board"


class TestApprovalCheck:
    def test_auto_approved_returns_none(self, governance):
        invoice = _make_invoice("200.00")
        result = governance.check_approval_required(invoice)
        assert result is None

    def test_manager_approval_creates_request(self, governance):
        invoice = _make_invoice("2000.00")
        approval = governance.check_approval_required(invoice)
        assert approval is not None
        assert approval.approver == "manager"
        assert approval.required_approvals == 1

    def test_ceo_approval_creates_request(self, governance):
        invoice = _make_invoice("20000.00")
        approval = governance.check_approval_required(invoice)
        assert approval is not None
        assert approval.approver == "ceo"
        assert approval.required_approvals == 2

    def test_approval_saved_to_vault(self, governance, vault_path):
        invoice = _make_invoice("2000.00")
        approval = governance.check_approval_required(invoice)
        file_path = vault_path / "governance" / "approvals" / "pending" / f"{approval.approval_id}.json"
        assert file_path.exists()


class TestFraudDetection:
    def test_max_amount_triggers_alert(self, governance):
        invoice = _make_invoice("200000.00")
        alerts = governance.check_fraud_triggers(invoice)
        assert len(alerts) >= 1
        assert any(a.trigger_rule == "max_amount_exceeded" for a in alerts)
        assert any(a.severity == "critical" for a in alerts)

    def test_normal_amount_no_alert(self, governance):
        invoice = _make_invoice("500.00")
        alerts = governance.check_fraud_triggers(invoice)
        assert len(alerts) == 0

    def test_suspicious_round_amount(self, governance):
        invoice = _make_invoice("10000.00")
        alerts = governance.check_fraud_triggers(invoice)
        round_alerts = [a for a in alerts if a.trigger_rule == "suspicious_round_amount"]
        assert len(round_alerts) == 1

    def test_duplicate_invoice_detection(self, governance, vault_path):
        # Create an existing invoice in draft
        inv1 = _make_invoice("5000.00", client_id="CLI-DUP")
        inv1.save_to_vault(vault_path)

        # Check a "duplicate" with same client and amount
        inv2 = _make_invoice("5000.00", client_id="CLI-DUP")
        alerts = governance.check_fraud_triggers(inv2)
        dup_alerts = [a for a in alerts if a.trigger_rule == "duplicate_invoice"]
        assert len(dup_alerts) == 1


class TestExposureLimits:
    def test_within_daily_limit(self, governance):
        assert governance.check_daily_exposure(Decimal("50000.00")) is True

    def test_exceeds_daily_limit(self, governance):
        governance.record_daily_exposure(Decimal("90000.00"))
        assert governance.check_daily_exposure(Decimal("20000.00")) is False

    def test_record_and_check(self, governance):
        governance.record_daily_exposure(Decimal("30000.00"))
        status = governance.get_daily_exposure()
        assert Decimal(status["current_total"]) == Decimal("30000.00")
        assert Decimal(status["remaining"]) == Decimal("70000.00")

    def test_exposure_utilization(self, governance):
        governance.record_daily_exposure(Decimal("50000.00"))
        status = governance.get_daily_exposure()
        assert status["utilization_pct"] == pytest.approx(50.0)


class TestPreInvoiceCheck:
    def test_small_invoice_auto_approved(self, governance):
        invoice = _make_invoice("200.00")
        result = governance.pre_invoice_check(invoice)
        assert result["approved"] is True
        assert result["approval"] is None
        assert len(result["fraud_alerts"]) == 0

    def test_large_invoice_needs_approval(self, governance):
        invoice = _make_invoice("2000.00")
        result = governance.pre_invoice_check(invoice)
        assert result["approved"] is False
        assert result["approval"] is not None
        assert "manager" in result["reason"]

    def test_critical_fraud_blocks_invoice(self, governance):
        invoice = _make_invoice("200000.00")
        result = governance.pre_invoice_check(invoice)
        assert result["approved"] is False
        assert "fraud alert" in result["reason"].lower()

    def test_exposure_limit_blocks_invoice(self, governance):
        governance.record_daily_exposure(Decimal("95000.00"))
        invoice = _make_invoice("10000.00")
        result = governance.pre_invoice_check(invoice)
        assert result["approved"] is False
        assert result["exposure_ok"] is False


class TestPrePaymentCheck:
    def test_normal_payment_approved(self, governance):
        payment = _make_payment("500.00")
        result = governance.pre_payment_check(payment)
        assert result["approved"] is True

    def test_exposure_limit_blocks_payment(self, governance):
        governance.record_daily_exposure(Decimal("95000.00"))
        payment = _make_payment("10000.00")
        result = governance.pre_payment_check(payment)
        assert result["approved"] is False
        assert result["exposure_ok"] is False
