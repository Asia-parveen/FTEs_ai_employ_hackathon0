"""Subscription Management Service - TASK-011

Production subscription lifecycle management:
- Create, activate, suspend, cancel, expire subscriptions
- Automated billing & renewal processing
- Churn indicator detection and alerts
- Integration with FinancialGovernance (exposure checks)
- Integration with OperationalModes (SUBSCRIPTION_BILLING capability)
- Vault-persisted with full audit trail
"""

import json
import logging
from datetime import datetime, date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional, Callable

from src.models.financial import (
    Subscription,
    SubscriptionStatus,
    BillingCycle,
)

logger = logging.getLogger(__name__)


class SubscriptionService:
    """Manages the complete subscription lifecycle.

    Integrates with:
    - FinancialGovernance: exposure checks before billing
    - OperationalModeManager: checks SUBSCRIPTION_BILLING capability
    """

    def __init__(
        self,
        vault_path: Path,
        mode_manager=None,
        governance=None,
        config: Optional[dict] = None,
        invoice_service=None,
        payment_service=None,
    ):
        self.vault_path = vault_path
        self.subs_root = vault_path / "subscriptions"
        self.billing_root = self.subs_root / "billing"
        self._mode_manager = mode_manager
        self._governance = governance
        self._config = config or {}
        self._invoice_service = invoice_service
        self._payment_service = payment_service
        self._callbacks: dict[str, list[Callable]] = {}

    # ── Create & activate ─────────────────────────────────

    def create_subscription(
        self,
        client_id: str,
        plan_id: str,
        plan_name: str,
        amount: Decimal,
        billing_cycle: BillingCycle,
        currency: str = "USD",
        start_date: Optional[date] = None,
        trial: bool = False,
        auto_renew: bool = True,
        payment_method: str = "",
    ) -> Subscription:
        """Create a new subscription (trial or active)."""
        start = start_date or date.today()
        cycle_days = {BillingCycle.MONTHLY: 30, BillingCycle.QUARTERLY: 90, BillingCycle.ANNUALLY: 365}
        next_billing = start + timedelta(days=cycle_days.get(billing_cycle, 30))

        sub = Subscription(
            client_id=client_id,
            plan_id=plan_id,
            plan_name=plan_name,
            amount=amount,
            currency=currency,
            billing_cycle=billing_cycle,
            start_date=start,
            next_billing_date=next_billing,
            status=SubscriptionStatus.TRIAL if trial else SubscriptionStatus.ACTIVE,
            auto_renew=auto_renew,
            payment_method=payment_method,
        )

        errors = sub.validate()
        if errors:
            raise ValueError(f"Subscription validation failed: {'; '.join(errors)}")

        sub.save_to_vault(self.vault_path)
        self._log_audit("created", sub)
        self._fire("created", sub)

        logger.info(f"Subscription {sub.subscription_id} created: {plan_name} for {client_id}")
        return sub

    def activate(self, subscription_id: str) -> Subscription:
        """Activate a trial subscription."""
        sub = self.get_subscription(subscription_id)
        if not sub:
            raise ValueError(f"Subscription {subscription_id} not found")

        old_path = self._find_file(subscription_id)
        sub.transition_to(SubscriptionStatus.ACTIVE)
        sub.save_to_vault(self.vault_path)

        if old_path and old_path.exists():
            old_path.unlink()

        self._log_audit("activated", sub)
        self._fire("activated", sub)
        return sub

    # ── Suspend & cancel ──────────────────────────────────

    def suspend(self, subscription_id: str, reason: str = "") -> Subscription:
        """Suspend an active subscription."""
        sub = self.get_subscription(subscription_id)
        if not sub:
            raise ValueError(f"Subscription {subscription_id} not found")

        old_path = self._find_file(subscription_id)
        sub.transition_to(SubscriptionStatus.SUSPENDED)
        sub.save_to_vault(self.vault_path)

        if old_path and old_path.exists():
            old_path.unlink()

        self._log_audit("suspended", sub)
        self._fire("suspended", sub)
        return sub

    def cancel(self, subscription_id: str, reason: str = "") -> Subscription:
        """Cancel a subscription."""
        sub = self.get_subscription(subscription_id)
        if not sub:
            raise ValueError(f"Subscription {subscription_id} not found")

        old_path = self._find_file(subscription_id)
        sub.transition_to(SubscriptionStatus.CANCELLED)
        sub.cancellation_reason = reason
        sub.save_to_vault(self.vault_path)

        if old_path and old_path.exists():
            old_path.unlink()

        self._log_audit("cancelled", sub)
        self._fire("cancelled", sub)
        return sub

    def expire(self, subscription_id: str) -> Subscription:
        """Expire a suspended subscription."""
        sub = self.get_subscription(subscription_id)
        if not sub:
            raise ValueError(f"Subscription {subscription_id} not found")

        old_path = self._find_file(subscription_id)
        sub.transition_to(SubscriptionStatus.EXPIRED)
        sub.save_to_vault(self.vault_path)

        if old_path and old_path.exists():
            old_path.unlink()

        self._log_audit("expired", sub)
        self._fire("expired", sub)
        return sub

    # ── Billing & renewal ─────────────────────────────────

    def process_billing_cycle(self) -> list[dict]:
        """Process all subscriptions due for billing today.

        Returns list of billing event results.
        """
        self._check_billing_capability()

        results = []
        today = date.today()
        active_dir = self.subs_root / "active"
        if not active_dir.exists():
            return results

        for fp in active_dir.glob("*.json"):
            try:
                sub = Subscription.load_from_vault(fp)
                if sub.status != SubscriptionStatus.ACTIVE:
                    continue
                if sub.next_billing_date > today:
                    continue

                result = self._bill_subscription(sub)
                results.append(result)
            except (json.JSONDecodeError, KeyError, ValueError) as e:
                logger.error(f"Failed to process billing for {fp}: {e}")
                results.append({"file": str(fp), "status": "error", "error": str(e)})

        return results

    def _bill_subscription(self, sub: Subscription) -> dict:
        """Attempt to bill a single subscription.

        Uses InvoiceService + PaymentService when available, falls back to
        simulated billing otherwise.
        """
        import uuid
        event_id = f"BILL-{uuid.uuid4().hex[:10]}"

        # Check governance exposure if available
        if self._governance:
            if not self._governance.check_daily_exposure(sub.amount):
                self._create_billing_event(
                    event_id, sub, "failed", "Daily exposure limit exceeded"
                )
                return {"subscription_id": sub.subscription_id, "status": "blocked", "reason": "exposure_limit"}

        # Use real financial services when injected
        if self._invoice_service and self._payment_service:
            try:
                # Due date is 30 days from today (not sub.next_billing_date which may be past)
                invoice_due = date.today() + timedelta(days=30)
                invoice = self._invoice_service.create_invoice(
                    client_id=sub.client_id,
                    client_name=sub.client_id,
                    line_items=[{
                        "description": f"Subscription: {sub.plan_name} ({sub.billing_cycle.value})",
                        "quantity": 1,
                        "unit_price": sub.amount,
                    }],
                    due_date=invoice_due,
                    currency=sub.currency,
                )
                self._invoice_service.send_invoice(invoice.invoice_id)

                from src.models.financial import PaymentMethod
                payment = self._payment_service.create_payment(
                    invoice_id=invoice.invoice_id,
                    client_id=sub.client_id,
                    amount=invoice.total_amount,
                    currency=sub.currency,
                    method=PaymentMethod.BANK_TRANSFER,
                )
                processed = self._payment_service.process_payment(payment.payment_id)

                from src.models.financial import PaymentStatus
                if processed.status == PaymentStatus.COMPLETED:
                    self._create_billing_event(event_id, sub, "successful")
                else:
                    self._create_billing_event(event_id, sub, "failed", "Payment processing failed")
                    return {"subscription_id": sub.subscription_id, "status": "failed", "reason": "payment_failed"}
            except Exception as e:
                logger.error(f"Financial service billing failed for {sub.subscription_id}: {e}")
                self._create_billing_event(event_id, sub, "failed", str(e))
                return {"subscription_id": sub.subscription_id, "status": "failed", "reason": str(e)}
        else:
            # Simulated billing fallback
            self._create_billing_event(event_id, sub, "successful")

        # Advance billing date
        sub.next_billing_date = sub.calculate_next_billing_date()
        sub.updated_at = datetime.now()

        # Record exposure
        if self._governance:
            self._governance.record_daily_exposure(sub.amount)

        old_path = self._find_file(sub.subscription_id)
        new_path = sub.save_to_vault(self.vault_path)
        if old_path and old_path.exists() and old_path != new_path:
            old_path.unlink()

        self._log_audit("billed", sub)
        return {"subscription_id": sub.subscription_id, "status": "successful", "amount": str(sub.amount)}

    def _create_billing_event(
        self, event_id: str, sub: Subscription, status: str, failure_reason: str = ""
    ) -> dict:
        """Save a billing event to vault."""
        event = {
            "event_id": event_id,
            "subscription_id": sub.subscription_id,
            "amount": str(sub.amount),
            "currency": sub.currency,
            "status": status,
            "billing_date": date.today().isoformat(),
            "created_at": datetime.now().isoformat(),
            "failure_reason": failure_reason,
        }
        status_dir = self.billing_root / status
        status_dir.mkdir(parents=True, exist_ok=True)
        fp = status_dir / f"{event_id}.json"
        fp.write_text(json.dumps(event, indent=2), encoding="utf-8")
        return event

    # ── Churn detection ───────────────────────────────────

    def detect_churn_indicators(self) -> list[dict]:
        """Identify subscriptions at risk of churning.

        Indicators:
        - Suspended for > 14 days
        - Failed billing attempts
        - Near trial expiry without activation
        """
        indicators = []

        # Suspended for too long
        suspended_dir = self.subs_root / "suspended"
        if suspended_dir.exists():
            for fp in suspended_dir.glob("*.json"):
                try:
                    sub = Subscription.load_from_vault(fp)
                    days_suspended = (datetime.now() - sub.updated_at).days
                    if days_suspended > 14:
                        indicators.append({
                            "type": "long_suspension",
                            "subscription_id": sub.subscription_id,
                            "client_id": sub.client_id,
                            "days_suspended": days_suspended,
                            "risk": "high",
                            "recommendation": "Contact client for reactivation or cancel",
                        })
                except (json.JSONDecodeError, KeyError):
                    continue

        # Failed billing events
        failed_dir = self.billing_root / "failed"
        if failed_dir.exists():
            failed_by_sub: dict[str, int] = {}
            for fp in failed_dir.glob("*.json"):
                try:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                    sid = data.get("subscription_id", "")
                    failed_by_sub[sid] = failed_by_sub.get(sid, 0) + 1
                except (json.JSONDecodeError, KeyError):
                    continue
            for sid, count in failed_by_sub.items():
                if count >= 2:
                    indicators.append({
                        "type": "repeated_billing_failure",
                        "subscription_id": sid,
                        "failure_count": count,
                        "risk": "high" if count >= 3 else "medium",
                        "recommendation": "Update payment method or contact client",
                    })

        # Trial subscriptions approaching expiry
        trial_dir = self.subs_root / "trial"
        if trial_dir.exists():
            for fp in trial_dir.glob("*.json"):
                try:
                    sub = Subscription.load_from_vault(fp)
                    days_in_trial = (date.today() - sub.start_date).days
                    if days_in_trial > 25:
                        indicators.append({
                            "type": "trial_expiring",
                            "subscription_id": sub.subscription_id,
                            "client_id": sub.client_id,
                            "days_in_trial": days_in_trial,
                            "risk": "medium",
                            "recommendation": "Send conversion offer",
                        })
                except (json.JSONDecodeError, KeyError):
                    continue

        return indicators

    # ── Renewal processing ────────────────────────────────

    def process_renewals(self) -> list[dict]:
        """Check for subscriptions that need renewal reminders.

        Returns subscriptions due within 7 days.
        """
        upcoming = []
        active_dir = self.subs_root / "active"
        if not active_dir.exists():
            return upcoming

        cutoff = date.today() + timedelta(days=7)
        for fp in active_dir.glob("*.json"):
            try:
                sub = Subscription.load_from_vault(fp)
                if sub.next_billing_date <= cutoff and not sub.auto_renew:
                    upcoming.append({
                        "subscription_id": sub.subscription_id,
                        "client_id": sub.client_id,
                        "plan_name": sub.plan_name,
                        "next_billing_date": sub.next_billing_date.isoformat(),
                        "amount": str(sub.amount),
                        "action": "renewal_reminder",
                    })
            except (json.JSONDecodeError, KeyError):
                continue

        return upcoming

    # ── Queries ───────────────────────────────────────────

    def get_subscription(self, subscription_id: str) -> Optional[Subscription]:
        """Find a subscription by ID across all status directories."""
        for status in SubscriptionStatus:
            fp = self.subs_root / status.value / f"{subscription_id}.json"
            if fp.exists():
                return Subscription.load_from_vault(fp)
        return None

    def list_subscriptions(
        self,
        status: Optional[SubscriptionStatus] = None,
        client_id: Optional[str] = None,
    ) -> list[Subscription]:
        """List subscriptions with optional filters."""
        statuses = [status] if status else list(SubscriptionStatus)
        results = []
        for s in statuses:
            status_dir = self.subs_root / s.value
            if not status_dir.exists():
                continue
            for fp in status_dir.glob("*.json"):
                try:
                    sub = Subscription.load_from_vault(fp)
                    if client_id and sub.client_id != client_id:
                        continue
                    results.append(sub)
                except (json.JSONDecodeError, KeyError):
                    continue
        return results

    def get_monthly_recurring_revenue(self) -> Decimal:
        """Calculate MRR from all active subscriptions."""
        mrr = Decimal("0.00")
        active_dir = self.subs_root / "active"
        if not active_dir.exists():
            return mrr
        for fp in active_dir.glob("*.json"):
            try:
                sub = Subscription.load_from_vault(fp)
                # Normalise to monthly
                if sub.billing_cycle == BillingCycle.MONTHLY:
                    mrr += sub.amount
                elif sub.billing_cycle == BillingCycle.QUARTERLY:
                    mrr += sub.amount / 3
                elif sub.billing_cycle == BillingCycle.ANNUALLY:
                    mrr += sub.amount / 12
            except (json.JSONDecodeError, KeyError):
                continue
        return mrr.quantize(Decimal("0.01"))

    def get_stats(self) -> dict:
        """Subscription statistics."""
        stats = {}
        for s in SubscriptionStatus:
            d = self.subs_root / s.value
            stats[s.value] = len(list(d.glob("*.json"))) if d.exists() else 0
        stats["mrr"] = str(self.get_monthly_recurring_revenue())
        return stats

    # ── Callbacks ─────────────────────────────────────────

    def on(self, event: str, callback: Callable) -> None:
        self._callbacks.setdefault(event, []).append(callback)

    def _fire(self, event: str, sub: Subscription) -> None:
        for cb in self._callbacks.get(event, []):
            try:
                cb(sub)
            except Exception as e:
                logger.error(f"Subscription callback failed for '{event}': {e}")

    # ── Internal helpers ──────────────────────────────────

    def _check_billing_capability(self) -> None:
        if self._mode_manager:
            from src.resilience.operational_modes import Capability
            self._mode_manager.require_capability(Capability.SUBSCRIPTION_BILLING)

    def _find_file(self, subscription_id: str) -> Optional[Path]:
        for status in SubscriptionStatus:
            fp = self.subs_root / status.value / f"{subscription_id}.json"
            if fp.exists():
                return fp
        return None

    def _log_audit(self, event_type: str, sub: Subscription) -> None:
        audit_dir = self.vault_path / "audit_logs" / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        fp = audit_dir / f"subscriptions-{today}.jsonl"
        entry = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "subscription_id": sub.subscription_id,
            "client_id": sub.client_id,
            "plan_name": sub.plan_name,
            "status": sub.status.value,
            "amount": str(sub.amount),
        }
        with open(fp, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
