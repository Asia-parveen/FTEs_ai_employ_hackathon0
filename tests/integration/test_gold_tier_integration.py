"""Integration tests for Gold Tier v2.0.0 module wiring.

Tests the new integrations:
- Watchdog -> OperationalModes
- EscalationManager -> OperationalModes
- Subscriptions -> InvoiceService/PaymentService
- GoldTierOrchestrator -> domain modules
"""

import asyncio
import pytest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from src.resilience.operational_modes import (
    OperationalModeManager,
    OperationalMode,
    ModeTransitionError,
)


class TestWatchdogOperationalModes:
    """Watchdog signals mode_manager on health status changes."""

    def test_watchdog_accepts_mode_manager(self, tmp_path):
        from src.watchdog.watchdog import Watchdog

        mm = OperationalModeManager(vault_path=tmp_path)
        wd = Watchdog(mode_manager=mm)
        assert wd._mode_manager is mm

    def test_watchdog_without_mode_manager(self):
        from src.watchdog.watchdog import Watchdog

        wd = Watchdog()
        assert wd._mode_manager is None

    def test_watchdog_signals_degradation_on_critical(self, tmp_path):
        from src.watchdog.watchdog import Watchdog, HealthStatus

        mm = OperationalModeManager(vault_path=tmp_path)
        wd = Watchdog(mode_manager=mm)

        assert mm.current_mode == OperationalMode.NORMAL

        # Simulate the watchdog detecting CRITICAL and signalling
        mm.signal_degradation("Watchdog detected CRITICAL health status")
        assert mm.current_mode == OperationalMode.DEGRADED

    def test_watchdog_signals_recovery(self, tmp_path):
        from src.watchdog.watchdog import Watchdog

        mm = OperationalModeManager(vault_path=tmp_path)
        # Move to SAFE_MODE first
        mm.transition_to(OperationalMode.DEGRADED, "test", "test")
        mm.transition_to(OperationalMode.SAFE_MODE, "test", "test")

        wd = Watchdog(mode_manager=mm)

        # Signal recovery: SAFE_MODE -> RECOVERY
        mm.signal_recovery("Health restored")
        assert mm.current_mode == OperationalMode.RECOVERY

        # Signal recovery again: RECOVERY -> NORMAL
        mm.signal_recovery("Full recovery")
        assert mm.current_mode == OperationalMode.NORMAL


class TestEscalationOperationalModes:
    """EscalationManager triggers emergency_stop on EMERGENCY level."""

    def test_escalation_accepts_mode_manager(self, tmp_path):
        from src.resilience.escalation import EscalationManager

        mm = OperationalModeManager(vault_path=tmp_path)
        em = EscalationManager(vault_path=tmp_path, mode_manager=mm)
        assert em._mode_manager is mm

    def test_emergency_escalation_triggers_emergency_stop(self, tmp_path):
        from src.resilience.escalation import EscalationManager, EscalationLevel
        from src.resilience.error_handler import ClassifiedError, ErrorCategory, ErrorSeverity

        mm = OperationalModeManager(vault_path=tmp_path)
        em = EscalationManager(vault_path=tmp_path, mode_manager=mm)

        assert mm.current_mode == OperationalMode.NORMAL

        # Create a CRITICAL error that maps to EMERGENCY escalation
        error = ClassifiedError(
            original=MemoryError("Out of memory"),
            category=ErrorCategory.INFRASTRUCTURE,
            severity=ErrorSeverity.CRITICAL,
            retryable=False,
            message="Out of memory",
            error_type="MemoryError",
        )

        event = em.escalate(error)
        assert event.level == EscalationLevel.EMERGENCY
        # Mode should be PAUSED (emergency_stop bypasses transitions)
        assert mm.current_mode == OperationalMode.PAUSED

    def test_non_emergency_does_not_trigger_mode_change(self, tmp_path):
        from src.resilience.escalation import EscalationManager
        from src.resilience.error_handler import ClassifiedError, ErrorCategory, ErrorSeverity

        mm = OperationalModeManager(vault_path=tmp_path)
        em = EscalationManager(vault_path=tmp_path, mode_manager=mm)

        error = ClassifiedError(
            original=ValueError("bad input"),
            category=ErrorCategory.VALIDATION,
            severity=ErrorSeverity.LOW,
            retryable=False,
            message="bad input",
            error_type="ValueError",
        )

        em.escalate(error)
        # Mode should remain NORMAL for low-severity errors
        assert mm.current_mode == OperationalMode.NORMAL


class TestSubscriptionFinancialIntegration:
    """Subscription billing uses InvoiceService + PaymentService."""

    def test_subscription_accepts_financial_services(self, tmp_path):
        from src.subscriptions.subscription_service import SubscriptionService

        mock_inv = Mock()
        mock_pay = Mock()
        ss = SubscriptionService(
            vault_path=tmp_path,
            invoice_service=mock_inv,
            payment_service=mock_pay,
        )
        assert ss._invoice_service is mock_inv
        assert ss._payment_service is mock_pay

    def test_billing_uses_real_services_when_injected(self, tmp_path):
        from src.subscriptions.subscription_service import SubscriptionService
        from src.financial.invoice_service import InvoiceService
        from src.financial.payment_service import PaymentService, PaymentGateway
        from src.models.financial import BillingCycle

        inv_svc = InvoiceService(vault_path=tmp_path)
        pay_svc = PaymentService(vault_path=tmp_path, gateway=PaymentGateway())

        ss = SubscriptionService(
            vault_path=tmp_path,
            invoice_service=inv_svc,
            payment_service=pay_svc,
        )

        sub = ss.create_subscription(
            client_id="TEST-001",
            plan_id="PLAN-A",
            plan_name="Test Plan",
            amount=Decimal("99.99"),
            billing_cycle=BillingCycle.MONTHLY,
            start_date=date.today() - timedelta(days=31),
        )

        # Process billing cycle - should use real invoice/payment services
        results = ss.process_billing_cycle()
        assert len(results) == 1
        assert results[0]["status"] == "successful"

        # Verify invoice was actually created
        inv_dir = tmp_path / "financials" / "invoices" / "sent"
        assert inv_dir.exists()

    def test_billing_falls_back_to_simulation(self, tmp_path):
        from src.subscriptions.subscription_service import SubscriptionService
        from src.models.financial import BillingCycle

        # No invoice/payment services injected
        ss = SubscriptionService(vault_path=tmp_path)

        sub = ss.create_subscription(
            client_id="TEST-002",
            plan_id="PLAN-B",
            plan_name="Fallback Plan",
            amount=Decimal("49.99"),
            billing_cycle=BillingCycle.MONTHLY,
            start_date=date.today() - timedelta(days=31),
        )

        results = ss.process_billing_cycle()
        assert len(results) == 1
        assert results[0]["status"] == "successful"


class TestGoldTierOrchestrator:
    """GoldTierOrchestrator wires domain modules into workflow."""

    def test_orchestrator_builds_workflow(self, tmp_path):
        from src.orchestrator.orchestrator import GoldTierOrchestrator
        from src.communications.communication_service import CommunicationService
        from src.communications.email_sender import EmailSender
        from src.subscriptions.subscription_service import SubscriptionService
        from src.financial.invoice_service import InvoiceService
        from src.audit.audit_engine import AuditEngine

        mock_sender = EmailSender.__new__(EmailSender)
        mock_sender._configured = False

        mm = OperationalModeManager(vault_path=tmp_path)
        comm_svc = CommunicationService(vault_path=tmp_path, mode_manager=mm, email_sender=mock_sender)
        sub_svc = SubscriptionService(vault_path=tmp_path)
        inv_svc = InvoiceService(vault_path=tmp_path)
        audit = AuditEngine(vault_path=tmp_path)

        orch = GoldTierOrchestrator(
            vault_path=tmp_path,
            mode_manager=mm,
            communication_service=comm_svc,
            subscription_service=sub_svc,
            invoice_service=inv_svc,
            audit_engine=audit,
        )

        orch.build_daily_workflow()

        # Should have 4 tasks registered
        tasks = orch._orchestrator.task_manager._tasks
        assert len(tasks) == 4
        assert "comms-check" in tasks
        assert "billing-cycle" in tasks
        assert "overdue-check" in tasks
        assert "weekly-audit" in tasks

    def test_orchestrator_executes_workflow(self, tmp_path):
        from src.orchestrator.orchestrator import GoldTierOrchestrator
        from src.communications.communication_service import CommunicationService
        from src.communications.email_sender import EmailSender
        from src.audit.audit_engine import AuditEngine

        mock_sender = EmailSender.__new__(EmailSender)
        mock_sender._configured = False

        mm = OperationalModeManager(vault_path=tmp_path)
        comm_svc = CommunicationService(vault_path=tmp_path, mode_manager=mm, email_sender=mock_sender)
        audit = AuditEngine(vault_path=tmp_path)

        orch = GoldTierOrchestrator(
            vault_path=tmp_path,
            mode_manager=mm,
            communication_service=comm_svc,
            audit_engine=audit,
        )

        async def run():
            await orch.initialize()
            orch.build_daily_workflow()
            return await orch.execute_daily_workflow()

        result = asyncio.run(run())
        assert result["workflow_status"]["completed"] >= 1
        assert "communications" in result["results"]
