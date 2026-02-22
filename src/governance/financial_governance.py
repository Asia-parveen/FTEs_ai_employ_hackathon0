"""Financial Governance Module - TASK-013

Implements financial controls including:
- Approval thresholds (auto, manager, CEO levels)
- Fraud detection triggers
- Exposure limit monitoring
- Daily spending limits
- Policy enforcement for financial operations
"""

import json
import logging
from datetime import datetime, date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

from src.models.financial import (
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentStatus,
    Approval,
    ApprovalType,
    ApprovalStatus,
    RiskLevel,
)

logger = logging.getLogger(__name__)


class GovernanceViolation(Exception):
    """Raised when a financial governance rule is violated."""

    def __init__(self, message: str, rule: str, severity: str = "high"):
        super().__init__(message)
        self.rule = rule
        self.severity = severity


@dataclass
class GovernanceConfig:
    """Financial governance thresholds and limits."""

    auto_approve_limit: Decimal = Decimal("500.00")
    manager_approve_limit: Decimal = Decimal("5000.00")
    ceo_approve_limit: Decimal = Decimal("50000.00")
    daily_exposure_limit: Decimal = Decimal("100000.00")
    # Fraud detection thresholds
    duplicate_invoice_window_hours: int = 24
    max_invoices_per_client_per_day: int = 10
    max_single_invoice_amount: Decimal = Decimal("100000.00")
    suspicious_amount_threshold: Decimal = Decimal("10000.00")
    # Rate limits
    max_payments_per_hour: int = 50
    max_refunds_per_day: int = 10


@dataclass
class FraudAlert:
    """Represents a fraud detection alert."""

    alert_id: str
    trigger_rule: str
    severity: str  # "low", "medium", "high", "critical"
    entity_type: str  # "invoice", "payment"
    entity_id: str
    description: str
    detected_at: datetime = field(default_factory=datetime.now)
    resolved: bool = False
    resolution_notes: str = ""

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "trigger_rule": self.trigger_rule,
            "severity": self.severity,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "description": self.description,
            "detected_at": self.detected_at.isoformat(),
            "resolved": self.resolved,
            "resolution_notes": self.resolution_notes,
        }


class FinancialGovernance:
    """Financial governance engine enforcing controls on all monetary operations.

    Responsibilities:
    - Determine approval requirements based on amount thresholds
    - Detect potential fraud patterns
    - Monitor and enforce exposure limits
    - Track daily spending and enforce budgets
    - Create approval requests for operations exceeding limits
    - Log all governance decisions for audit
    """

    def __init__(self, vault_path: Path, config: Optional[GovernanceConfig] = None):
        self.vault_path = vault_path
        self.config = config or GovernanceConfig()
        self.audit_root = vault_path / "audit_logs"
        self.approvals_root = vault_path / "governance" / "approvals"
        self._fraud_alerts: list[FraudAlert] = []
        self._daily_totals: dict[str, Decimal] = {}

    # ── Approval Threshold Logic ──────────────────────────────────

    def determine_approval_level(self, amount: Decimal) -> str:
        """Determine the required approval level for a financial operation.

        Returns:
            "auto" | "manager" | "ceo" | "board"
        """
        if amount <= self.config.auto_approve_limit:
            return "auto"
        elif amount <= self.config.manager_approve_limit:
            return "manager"
        elif amount <= self.config.ceo_approve_limit:
            return "ceo"
        else:
            return "board"

    def check_approval_required(self, invoice: Invoice) -> Optional[Approval]:
        """Check if an invoice requires approval and create request if needed.

        Returns:
            Approval object if approval is required, None if auto-approved
        """
        level = self.determine_approval_level(invoice.total_amount)

        if level == "auto":
            self._log_governance_event(
                "auto_approved",
                f"Invoice {invoice.invoice_id} auto-approved ({invoice.total_amount} {invoice.currency})",
                {"invoice_id": invoice.invoice_id, "amount": str(invoice.total_amount)},
            )
            return None

        # Create approval request
        risk = RiskLevel.LOW if level == "manager" else RiskLevel.MEDIUM
        if level == "board":
            risk = RiskLevel.HIGH

        required_approvals = 1 if level == "manager" else 2

        approval = Approval(
            requestor="system",
            approver=level,
            request_type=ApprovalType.FINANCIAL,
            business_justification=f"Invoice {invoice.invoice_id} for {invoice.client_name} "
            f"requires {level}-level approval ({invoice.total_amount} {invoice.currency})",
            risk_level=risk,
            required_approvals=required_approvals,
            financial_impact=invoice.total_amount,
        )

        approval.save_to_vault(self.vault_path)
        self._log_governance_event(
            "approval_required",
            f"Invoice {invoice.invoice_id} requires {level} approval",
            {
                "invoice_id": invoice.invoice_id,
                "amount": str(invoice.total_amount),
                "approval_id": approval.approval_id,
                "level": level,
            },
        )

        logger.info(
            f"Invoice {invoice.invoice_id} requires {level} approval "
            f"({invoice.total_amount} {invoice.currency})"
        )

        return approval

    # ── Fraud Detection ──────────────────────────────────

    def check_fraud_triggers(self, invoice: Invoice) -> list[FraudAlert]:
        """Run fraud detection checks against an invoice.

        Returns:
            List of FraudAlert objects for any triggered rules
        """
        alerts = []

        # Check 1: Unusually large amount
        if invoice.total_amount > self.config.max_single_invoice_amount:
            alerts.append(self._create_alert(
                rule="max_amount_exceeded",
                severity="critical",
                entity_type="invoice",
                entity_id=invoice.invoice_id,
                description=f"Invoice amount {invoice.total_amount} exceeds maximum "
                f"threshold of {self.config.max_single_invoice_amount}",
            ))

        # Check 2: Suspicious round amounts
        if (
            invoice.total_amount >= self.config.suspicious_amount_threshold
            and invoice.total_amount == invoice.total_amount.quantize(Decimal("1000"))
        ):
            alerts.append(self._create_alert(
                rule="suspicious_round_amount",
                severity="medium",
                entity_type="invoice",
                entity_id=invoice.invoice_id,
                description=f"Suspicious round amount: {invoice.total_amount} {invoice.currency}",
            ))

        # Check 3: Duplicate invoice detection
        duplicates = self._check_duplicate_invoice(invoice)
        if duplicates:
            alerts.append(self._create_alert(
                rule="duplicate_invoice",
                severity="high",
                entity_type="invoice",
                entity_id=invoice.invoice_id,
                description=f"Possible duplicate invoice. Similar invoices found: "
                f"{', '.join(duplicates)}",
            ))

        # Check 4: Excessive invoices per client per day
        daily_count = self._count_client_invoices_today(invoice.client_id)
        if daily_count >= self.config.max_invoices_per_client_per_day:
            alerts.append(self._create_alert(
                rule="excessive_client_invoices",
                severity="high",
                entity_type="invoice",
                entity_id=invoice.invoice_id,
                description=f"Client {invoice.client_id} has {daily_count} invoices today "
                f"(limit: {self.config.max_invoices_per_client_per_day})",
            ))

        # Store and log alerts
        self._fraud_alerts.extend(alerts)
        for alert in alerts:
            self._log_governance_event(
                "fraud_alert",
                alert.description,
                alert.to_dict(),
            )

        return alerts

    def check_payment_fraud(self, payment: Payment) -> list[FraudAlert]:
        """Run fraud detection checks against a payment."""
        alerts = []

        # Check payment rate limit
        hourly_count = self._count_payments_last_hour()
        if hourly_count >= self.config.max_payments_per_hour:
            alerts.append(self._create_alert(
                rule="payment_rate_exceeded",
                severity="high",
                entity_type="payment",
                entity_id=payment.payment_id,
                description=f"Payment rate limit exceeded: {hourly_count} payments in last hour "
                f"(limit: {self.config.max_payments_per_hour})",
            ))

        self._fraud_alerts.extend(alerts)
        return alerts

    # ── Exposure Limits ──────────────────────────────────

    def check_daily_exposure(self, amount: Decimal) -> bool:
        """Check if a new transaction would exceed the daily exposure limit.

        Returns:
            True if within limits, False if would exceed
        """
        today = date.today().isoformat()
        current_total = self._daily_totals.get(today, Decimal("0.00"))
        new_total = current_total + amount

        if new_total > self.config.daily_exposure_limit:
            self._log_governance_event(
                "exposure_limit_breach",
                f"Daily exposure limit would be exceeded: "
                f"{new_total} > {self.config.daily_exposure_limit}",
                {
                    "current_total": str(current_total),
                    "new_amount": str(amount),
                    "new_total": str(new_total),
                    "limit": str(self.config.daily_exposure_limit),
                },
            )
            logger.warning(
                f"Daily exposure limit breach: {new_total} > {self.config.daily_exposure_limit}"
            )
            return False

        return True

    def record_daily_exposure(self, amount: Decimal) -> Decimal:
        """Record a financial transaction against the daily exposure tracker.

        Returns:
            Updated daily total
        """
        today = date.today().isoformat()
        current = self._daily_totals.get(today, Decimal("0.00"))
        new_total = current + amount
        self._daily_totals[today] = new_total
        return new_total

    def get_daily_exposure(self) -> dict:
        """Get current daily exposure status."""
        today = date.today().isoformat()
        current = self._daily_totals.get(today, Decimal("0.00"))
        limit = self.config.daily_exposure_limit
        return {
            "date": today,
            "current_total": str(current),
            "limit": str(limit),
            "remaining": str(limit - current),
            "utilization_pct": float(current / limit * 100) if limit > 0 else 0,
        }

    # ── Full Governance Check Pipeline ──────────────────────────────────

    def pre_invoice_check(self, invoice: Invoice) -> dict:
        """Run all governance checks before processing an invoice.

        Returns:
            dict with 'approved' bool, 'approval' (if needed), 'fraud_alerts', 'exposure_ok'
        """
        result = {
            "approved": False,
            "approval": None,
            "fraud_alerts": [],
            "exposure_ok": True,
            "reason": "",
        }

        # Step 1: Fraud detection
        fraud_alerts = self.check_fraud_triggers(invoice)
        result["fraud_alerts"] = [a.to_dict() for a in fraud_alerts]

        # Block on critical fraud alerts
        critical_alerts = [a for a in fraud_alerts if a.severity == "critical"]
        if critical_alerts:
            result["reason"] = f"Blocked by critical fraud alert: {critical_alerts[0].description}"
            return result

        # Step 2: Exposure limit check
        exposure_ok = self.check_daily_exposure(invoice.total_amount)
        result["exposure_ok"] = exposure_ok
        if not exposure_ok:
            result["reason"] = "Daily exposure limit would be exceeded"
            return result

        # Step 3: Approval threshold check
        approval = self.check_approval_required(invoice)
        result["approval"] = approval

        if approval is None:
            # Auto-approved
            result["approved"] = True
            self.record_daily_exposure(invoice.total_amount)
        else:
            result["reason"] = (
                f"Requires {approval.approver}-level approval "
                f"(approval_id: {approval.approval_id})"
            )

        return result

    def pre_payment_check(self, payment: Payment) -> dict:
        """Run governance checks before processing a payment."""
        result = {
            "approved": False,
            "fraud_alerts": [],
            "exposure_ok": True,
            "reason": "",
        }

        # Fraud checks
        fraud_alerts = self.check_payment_fraud(payment)
        result["fraud_alerts"] = [a.to_dict() for a in fraud_alerts]

        critical_alerts = [a for a in fraud_alerts if a.severity in ("critical", "high")]
        if critical_alerts:
            result["reason"] = f"Blocked by fraud alert: {critical_alerts[0].description}"
            return result

        # Exposure check
        if not self.check_daily_exposure(payment.amount):
            result["exposure_ok"] = False
            result["reason"] = "Daily exposure limit would be exceeded"
            return result

        result["approved"] = True
        self.record_daily_exposure(payment.amount)
        return result

    # ── Helpers ──────────────────────────────────

    def _check_duplicate_invoice(self, invoice: Invoice) -> list[str]:
        """Check for potential duplicate invoices."""
        duplicates = []
        # Check recent drafts and sent invoices for same client + similar amount
        for status_name in ["draft", "sent"]:
            status_dir = self.vault_path / "financials" / "invoices" / status_name
            if not status_dir.exists():
                continue
            for file_path in status_dir.glob("*.json"):
                if file_path.stem == invoice.invoice_id:
                    continue
                try:
                    existing = Invoice.load_from_vault(file_path)
                    if (
                        existing.client_id == invoice.client_id
                        and existing.total_amount == invoice.total_amount
                        and abs((existing.created_at - invoice.created_at).total_seconds())
                        < self.config.duplicate_invoice_window_hours * 3600
                    ):
                        duplicates.append(existing.invoice_id)
                except Exception:
                    continue
        return duplicates

    def _count_client_invoices_today(self, client_id: str) -> int:
        """Count invoices created today for a specific client."""
        count = 0
        today = date.today()
        for status_name in ["draft", "sent", "paid"]:
            status_dir = self.vault_path / "financials" / "invoices" / status_name
            if not status_dir.exists():
                continue
            for file_path in status_dir.glob("*.json"):
                try:
                    data = json.loads(file_path.read_text(encoding="utf-8"))
                    if (
                        data.get("client_id") == client_id
                        and data.get("created_at", "")[:10] == today.isoformat()
                    ):
                        count += 1
                except Exception:
                    continue
        return count

    def _count_payments_last_hour(self) -> int:
        """Count payments processed in the last hour."""
        count = 0
        one_hour_ago = datetime.now() - timedelta(hours=1)
        for status_name in ["processing", "completed"]:
            status_dir = self.vault_path / "financials" / "payments" / status_name
            if not status_dir.exists():
                continue
            for file_path in status_dir.glob("*.json"):
                try:
                    data = json.loads(file_path.read_text(encoding="utf-8"))
                    created = data.get("created_at", "")
                    if created and datetime.fromisoformat(created) > one_hour_ago:
                        count += 1
                except Exception:
                    continue
        return count

    def _create_alert(
        self, rule: str, severity: str, entity_type: str, entity_id: str, description: str
    ) -> FraudAlert:
        import uuid

        return FraudAlert(
            alert_id=f"FRAUD-{uuid.uuid4().hex[:8]}",
            trigger_rule=rule,
            severity=severity,
            entity_type=entity_type,
            entity_id=entity_id,
            description=description,
        )

    def _log_governance_event(self, event_type: str, message: str, data: dict) -> None:
        """Log governance event to audit trail."""
        audit_dir = self.audit_root / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)

        today = date.today().isoformat()
        audit_file = audit_dir / f"governance-{today}.jsonl"

        entry = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "message": message,
            "data": data,
        }

        with open(audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def get_pending_approvals(self) -> list[dict]:
        """List all pending financial approvals."""
        pending_dir = self.approvals_root / "pending"
        if not pending_dir.exists():
            return []

        approvals = []
        for file_path in pending_dir.glob("*.json"):
            try:
                data = json.loads(file_path.read_text(encoding="utf-8"))
                approvals.append(data)
            except Exception:
                continue
        return approvals

    def get_fraud_alerts(self, unresolved_only: bool = True) -> list[dict]:
        """Get fraud alerts, optionally filtered to unresolved only."""
        if unresolved_only:
            return [a.to_dict() for a in self._fraud_alerts if not a.resolved]
        return [a.to_dict() for a in self._fraud_alerts]
