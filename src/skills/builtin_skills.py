"""Built-in skills wrapping existing Gold Tier services.

Each skill delegates to an existing service — no logic duplication.
"""

import logging
from pathlib import Path
from typing import Optional

from .engine import BaseSkill, SkillCategory, SkillResult, SkillStatus

logger = logging.getLogger(__name__)


class InvoiceReportSkill(BaseSkill):
    """Reports on invoice status across the vault."""

    def __init__(self, invoice_service):
        self._service = invoice_service

    @property
    def name(self) -> str:
        return "invoice_report"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.FINANCIAL

    @property
    def description(self) -> str:
        return "Generate invoice status report (outstanding, overdue, totals)"

    def execute(self, **kwargs) -> SkillResult:
        outstanding = self._service.get_outstanding_total()
        overdue = self._service.check_overdue_invoices()
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={
                "outstanding_total": str(outstanding),
                "overdue_count": len(overdue),
                "overdue_invoices": [inv.invoice_id for inv in overdue],
            },
        )


class PaymentReportSkill(BaseSkill):
    """Reports on payment status across the vault."""

    def __init__(self, payment_service):
        self._service = payment_service

    @property
    def name(self) -> str:
        return "payment_report"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.FINANCIAL

    @property
    def description(self) -> str:
        return "Generate payment collection report (total collected, pending)"

    def execute(self, **kwargs) -> SkillResult:
        collected = self._service.get_total_collected()
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={
                "total_collected": str(collected),
            },
        )


class CommunicationReportSkill(BaseSkill):
    """Reports on client communication status."""

    def __init__(self, communication_service):
        self._service = communication_service

    @property
    def name(self) -> str:
        return "communication_report"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.COMMUNICATION

    @property
    def description(self) -> str:
        return "Report on client communications (pending, escalated, stats)"

    def execute(self, **kwargs) -> SkillResult:
        stats = self._service.get_stats()
        escalated = self._service.get_escalated()
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={
                "stats": stats,
                "escalated_count": len(escalated),
            },
        )


class SubscriptionReportSkill(BaseSkill):
    """Reports on subscription status and MRR."""

    def __init__(self, subscription_service):
        self._service = subscription_service

    @property
    def name(self) -> str:
        return "subscription_report"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.SUBSCRIPTION

    @property
    def description(self) -> str:
        return "Report on subscriptions (active count, MRR, churn indicators)"

    def execute(self, **kwargs) -> SkillResult:
        stats = self._service.get_stats()
        mrr = self._service.get_monthly_recurring_revenue()
        churn = self._service.detect_churn_indicators()
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={
                "stats": stats,
                "mrr": str(mrr),
                "churn_indicators": len(churn),
            },
        )


class AuditReportSkill(BaseSkill):
    """Runs the weekly audit and returns KPI summary."""

    def __init__(self, audit_engine):
        self._engine = audit_engine

    @property
    def name(self) -> str:
        return "audit_report"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.AUDIT

    @property
    def description(self) -> str:
        return "Run weekly audit (KPIs, compliance, waste detection, CEO briefing)"

    def execute(self, **kwargs) -> SkillResult:
        report = self._engine.run_weekly_audit()
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={
                "overall_status": report.overall_status,
                "kpi_count": len(report.kpis),
                "warnings": len(report.warnings),
                "recommendations": len(report.recommendations),
            },
        )


class GovernanceCheckSkill(BaseSkill):
    """Reports on financial governance status."""

    def __init__(self, governance):
        self._governance = governance

    @property
    def name(self) -> str:
        return "governance_check"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.GOVERNANCE

    @property
    def description(self) -> str:
        return "Check financial governance status (exposure, fraud alerts)"

    def execute(self, **kwargs) -> SkillResult:
        exposure = self._governance.get_daily_exposure()
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={
                "daily_exposure": exposure.get("current_total", "0.00"),
                "exposure_utilization_pct": exposure.get("utilization_pct", 0.0),
                "daily_limit": exposure.get("limit", "100000.00"),
                "auto_approve_limit": str(self._governance.config.auto_approve_limit),
            },
        )


def register_builtin_skills(
    engine,
    invoice_service=None,
    payment_service=None,
    communication_service=None,
    subscription_service=None,
    audit_engine=None,
    governance=None,
) -> int:
    """Register all available built-in skills with the engine.

    Only registers skills for services that are provided (non-None).
    Returns the number of skills registered.
    """
    count = 0

    if invoice_service:
        engine.register_skill(InvoiceReportSkill(invoice_service))
        count += 1

    if payment_service:
        engine.register_skill(PaymentReportSkill(payment_service))
        count += 1

    if communication_service:
        engine.register_skill(CommunicationReportSkill(communication_service))
        count += 1

    if subscription_service:
        engine.register_skill(SubscriptionReportSkill(subscription_service))
        count += 1

    if audit_engine:
        engine.register_skill(AuditReportSkill(audit_engine))
        count += 1

    if governance:
        engine.register_skill(GovernanceCheckSkill(governance))
        count += 1

    return count
