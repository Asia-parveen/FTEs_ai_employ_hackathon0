"""Unit tests for Gold Tier financial data models."""

import json
import pytest
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from src.models.financial import (
    Invoice,
    InvoiceStatus,
    LineItem,
    Payment,
    PaymentMethod,
    PaymentStatus,
    Subscription,
    SubscriptionStatus,
    BillingCycle,
    Approval,
    ApprovalType,
    ApprovalStatus,
    RiskLevel,
    InvalidTransitionError,
)


# ── LineItem Tests ──────────────────────────────────


class TestLineItem:
    def test_auto_calculates_total(self):
        item = LineItem(item_id="LI-001", description="Widget", quantity=5, unit_price=Decimal("10.00"))
        assert item.total_amount == Decimal("50.00")

    def test_validates_positive_quantity(self):
        item = LineItem(item_id="LI-001", description="Widget", quantity=0, unit_price=Decimal("10.00"))
        errors = item.validate()
        assert "quantity must be positive" in errors[0].lower()

    def test_validates_non_negative_price(self):
        item = LineItem(item_id="LI-001", description="Widget", quantity=1, unit_price=Decimal("-5.00"))
        errors = item.validate()
        assert "non-negative" in errors[0].lower()


# ── Invoice Tests ──────────────────────────────────


class TestInvoice:
    def _make_invoice(self, **kwargs):
        defaults = {
            "client_id": "CLI-001",
            "client_name": "Acme Corp",
            "amount": Decimal("100.00"),
            "currency": "USD",
            "due_date": date.today() + timedelta(days=30),
            "issue_date": date.today(),
            "line_items": [
                LineItem("LI-001", "Service A", 1, Decimal("100.00")),
            ],
            "total_amount": Decimal("100.00"),
        }
        defaults.update(kwargs)
        return Invoice(**defaults)

    def test_creates_with_defaults(self):
        inv = self._make_invoice()
        assert inv.status == InvoiceStatus.DRAFT
        assert inv.invoice_id.startswith("INV-")
        assert inv.payment_terms == "Net 30"

    def test_validates_positive_amount(self):
        inv = self._make_invoice(amount=Decimal("-10.00"), total_amount=Decimal("-10.00"))
        errors = inv.validate()
        assert any("positive" in e.lower() for e in errors)

    def test_validates_due_date_after_issue(self):
        inv = self._make_invoice(
            issue_date=date.today(),
            due_date=date.today() - timedelta(days=1),
        )
        errors = inv.validate()
        assert any("due date" in e.lower() for e in errors)

    def test_transition_draft_to_sent(self):
        inv = self._make_invoice()
        inv.transition_to(InvoiceStatus.SENT)
        assert inv.status == InvoiceStatus.SENT

    def test_transition_sent_to_paid(self):
        inv = self._make_invoice()
        inv.transition_to(InvoiceStatus.SENT)
        inv.transition_to(InvoiceStatus.PAID)
        assert inv.status == InvoiceStatus.PAID

    def test_invalid_transition_draft_to_paid(self):
        inv = self._make_invoice()
        with pytest.raises(InvalidTransitionError):
            inv.transition_to(InvoiceStatus.PAID)

    def test_invalid_transition_paid_to_sent(self):
        inv = self._make_invoice()
        inv.transition_to(InvoiceStatus.SENT)
        inv.transition_to(InvoiceStatus.PAID)
        with pytest.raises(InvalidTransitionError):
            inv.transition_to(InvoiceStatus.SENT)

    def test_is_overdue(self):
        inv = self._make_invoice(due_date=date.today() - timedelta(days=1))
        inv.status = InvoiceStatus.SENT
        assert inv.is_overdue() is True

    def test_not_overdue_when_draft(self):
        inv = self._make_invoice(due_date=date.today() - timedelta(days=1))
        assert inv.is_overdue() is False

    def test_serialization_roundtrip(self):
        inv = self._make_invoice()
        data = inv.to_dict()
        assert data["client_id"] == "CLI-001"
        assert data["status"] == "draft"
        assert isinstance(data["amount"], str)

        restored = Invoice.from_dict(data)
        assert restored.client_id == inv.client_id
        assert restored.amount == inv.amount
        assert restored.status == inv.status

    def test_json_roundtrip(self):
        inv = self._make_invoice()
        json_str = inv.to_json()
        data = json.loads(json_str)
        restored = Invoice.from_dict(data)
        assert restored.invoice_id == inv.invoice_id

    def test_vault_save_load(self, tmp_path):
        inv = self._make_invoice()
        file_path = inv.save_to_vault(tmp_path)
        assert file_path.exists()
        assert "draft" in str(file_path)

        loaded = Invoice.load_from_vault(file_path)
        assert loaded.invoice_id == inv.invoice_id
        assert loaded.total_amount == inv.total_amount


# ── Payment Tests ──────────────────────────────────


class TestPayment:
    def _make_payment(self, **kwargs):
        defaults = {
            "invoice_id": "INV-001",
            "client_id": "CLI-001",
            "amount": Decimal("100.00"),
            "currency": "USD",
            "method": PaymentMethod.CREDIT_CARD,
        }
        defaults.update(kwargs)
        return Payment(**defaults)

    def test_creates_with_defaults(self):
        pay = self._make_payment()
        assert pay.status == PaymentStatus.PENDING
        assert pay.payment_id.startswith("PAY-")
        assert pay.net_amount == Decimal("100.00")

    def test_calculates_net_amount(self):
        pay = self._make_payment(fee_amount=Decimal("2.90"))
        assert pay.net_amount == Decimal("97.10")

    def test_transition_to_completed(self):
        pay = self._make_payment()
        pay.transition_to(PaymentStatus.PROCESSING)
        pay.transaction_id = "TXN-123"
        pay.transition_to(PaymentStatus.COMPLETED)
        assert pay.status == PaymentStatus.COMPLETED
        assert pay.processed_at is not None

    def test_transition_to_refunded(self):
        pay = self._make_payment()
        pay.transition_to(PaymentStatus.PROCESSING)
        pay.transaction_id = "TXN-123"
        pay.transition_to(PaymentStatus.COMPLETED)
        pay.transition_to(PaymentStatus.REFUNDED)
        assert pay.status == PaymentStatus.REFUNDED
        assert pay.refunded_at is not None

    def test_invalid_transition_pending_to_completed(self):
        pay = self._make_payment()
        with pytest.raises(InvalidTransitionError):
            pay.transition_to(PaymentStatus.COMPLETED)

    def test_vault_save_load(self, tmp_path):
        pay = self._make_payment()
        file_path = pay.save_to_vault(tmp_path)
        assert file_path.exists()

        loaded = Payment.load_from_vault(file_path)
        assert loaded.payment_id == pay.payment_id
        assert loaded.amount == pay.amount


# ── Subscription Tests ──────────────────────────────────


class TestSubscription:
    def _make_subscription(self, **kwargs):
        defaults = {
            "client_id": "CLI-001",
            "plan_id": "PLAN-001",
            "plan_name": "Pro",
            "amount": Decimal("49.99"),
            "currency": "USD",
            "billing_cycle": BillingCycle.MONTHLY,
            "start_date": date.today(),
            "next_billing_date": date.today() + timedelta(days=30),
        }
        defaults.update(kwargs)
        return Subscription(**defaults)

    def test_creates_with_defaults(self):
        sub = self._make_subscription()
        assert sub.status == SubscriptionStatus.TRIAL
        assert sub.auto_renew is True

    def test_transition_trial_to_active(self):
        sub = self._make_subscription()
        sub.transition_to(SubscriptionStatus.ACTIVE)
        assert sub.status == SubscriptionStatus.ACTIVE

    def test_transition_active_to_cancelled(self):
        sub = self._make_subscription()
        sub.transition_to(SubscriptionStatus.ACTIVE)
        sub.transition_to(SubscriptionStatus.CANCELLED)
        assert sub.status == SubscriptionStatus.CANCELLED
        assert sub.cancelled_at is not None

    def test_invalid_transition_cancelled_to_active(self):
        sub = self._make_subscription()
        sub.transition_to(SubscriptionStatus.ACTIVE)
        sub.transition_to(SubscriptionStatus.CANCELLED)
        with pytest.raises(InvalidTransitionError):
            sub.transition_to(SubscriptionStatus.ACTIVE)

    def test_calculate_next_billing_monthly(self):
        sub = self._make_subscription(
            next_billing_date=date(2026, 1, 1),
            billing_cycle=BillingCycle.MONTHLY,
        )
        assert sub.calculate_next_billing_date() == date(2026, 1, 31)

    def test_vault_save_load(self, tmp_path):
        sub = self._make_subscription()
        file_path = sub.save_to_vault(tmp_path)
        assert file_path.exists()
        loaded = Subscription.load_from_vault(file_path)
        assert loaded.subscription_id == sub.subscription_id


# ── Approval Tests ──────────────────────────────────


class TestApproval:
    def _make_approval(self, **kwargs):
        defaults = {
            "requestor": "system",
            "approver": "manager",
            "request_type": ApprovalType.FINANCIAL,
            "business_justification": "Invoice approval required",
            "risk_level": RiskLevel.MEDIUM,
            "financial_impact": Decimal("5000.00"),
        }
        defaults.update(kwargs)
        return Approval(**defaults)

    def test_creates_with_pending_status(self):
        approval = self._make_approval()
        assert approval.status == ApprovalStatus.PENDING
        assert approval.approval_id.startswith("APR-")

    def test_approve_single_approver(self):
        approval = self._make_approval(required_approvals=1)
        result = approval.approve("user-123", "Looks good")
        assert result is True
        assert approval.status == ApprovalStatus.APPROVED

    def test_approve_multiple_approvers(self):
        approval = self._make_approval(required_approvals=2)
        result1 = approval.approve("user-1", "OK")
        assert result1 is False  # Need 2 approvals
        result2 = approval.approve("user-2", "Also OK")
        assert result2 is True
        assert approval.status == ApprovalStatus.APPROVED

    def test_reject(self):
        approval = self._make_approval()
        approval.reject("user-1", "Not justified")
        assert approval.status == ApprovalStatus.REJECTED

    def test_expired_approval(self):
        approval = self._make_approval(
            expires_at=datetime.now() - timedelta(hours=1),
        )
        result = approval.approve("user-1")
        assert result is False
        assert approval.status == ApprovalStatus.EXPIRED

    def test_vault_save(self, tmp_path):
        approval = self._make_approval()
        file_path = approval.save_to_vault(tmp_path)
        assert file_path.exists()
        assert "pending" in str(file_path)
