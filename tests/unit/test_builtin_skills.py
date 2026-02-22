"""Tests for built-in skills wrapping existing services."""

import pytest
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

from src.skills.engine import SkillEngine, SkillStatus, SkillCategory
from src.skills.builtin_skills import (
    InvoiceReportSkill,
    PaymentReportSkill,
    CommunicationReportSkill,
    SubscriptionReportSkill,
    AuditReportSkill,
    GovernanceCheckSkill,
    register_builtin_skills,
)


class TestInvoiceReportSkill:
    def test_execute(self):
        mock_svc = Mock()
        mock_svc.get_outstanding_total.return_value = Decimal("5000.00")
        mock_svc.check_overdue_invoices.return_value = []

        skill = InvoiceReportSkill(mock_svc)
        result = skill.execute()

        assert result.status == SkillStatus.SUCCESS
        assert result.data["outstanding_total"] == "5000.00"
        assert result.data["overdue_count"] == 0

    def test_properties(self):
        skill = InvoiceReportSkill(Mock())
        assert skill.name == "invoice_report"
        assert skill.category == SkillCategory.FINANCIAL


class TestPaymentReportSkill:
    def test_execute(self):
        mock_svc = Mock()
        mock_svc.get_total_collected.return_value = Decimal("12000.00")

        skill = PaymentReportSkill(mock_svc)
        result = skill.execute()

        assert result.status == SkillStatus.SUCCESS
        assert result.data["total_collected"] == "12000.00"


class TestCommunicationReportSkill:
    def test_execute(self):
        mock_svc = Mock()
        mock_svc.get_stats.return_value = {"received": 10, "completed": 8}
        mock_svc.get_escalated.return_value = [Mock(), Mock()]

        skill = CommunicationReportSkill(mock_svc)
        result = skill.execute()

        assert result.status == SkillStatus.SUCCESS
        assert result.data["escalated_count"] == 2


class TestSubscriptionReportSkill:
    def test_execute(self):
        mock_svc = Mock()
        mock_svc.get_stats.return_value = {"active": 5, "trial": 2}
        mock_svc.get_monthly_recurring_revenue.return_value = Decimal("1499.95")
        mock_svc.detect_churn_indicators.return_value = []

        skill = SubscriptionReportSkill(mock_svc)
        result = skill.execute()

        assert result.status == SkillStatus.SUCCESS
        assert result.data["mrr"] == "1499.95"
        assert result.data["churn_indicators"] == 0


class TestAuditReportSkill:
    def test_execute(self):
        mock_engine = Mock()
        mock_report = Mock()
        mock_report.overall_status = "healthy"
        mock_report.kpis = [Mock()] * 11
        mock_report.warnings = []
        mock_report.recommendations = ["Fix X"]
        mock_engine.run_weekly_audit.return_value = mock_report

        skill = AuditReportSkill(mock_engine)
        result = skill.execute()

        assert result.status == SkillStatus.SUCCESS
        assert result.data["overall_status"] == "healthy"
        assert result.data["kpi_count"] == 11


class TestGovernanceCheckSkill:
    def test_execute(self):
        mock_gov = Mock()
        mock_gov.get_daily_exposure.return_value = {
            "current_total": "25000.00",
            "limit": "100000.00",
            "utilization_pct": 25.0,
        }
        mock_config = Mock()
        mock_config.auto_approve_limit = Decimal("500.00")
        mock_gov.config = mock_config

        skill = GovernanceCheckSkill(mock_gov)
        result = skill.execute()

        assert result.status == SkillStatus.SUCCESS
        assert result.data["exposure_utilization_pct"] == 25.0
        assert result.data["daily_exposure"] == "25000.00"


class TestRegisterBuiltinSkills:
    def test_registers_all_when_services_provided(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        count = register_builtin_skills(
            engine,
            invoice_service=Mock(),
            payment_service=Mock(),
            communication_service=Mock(),
            subscription_service=Mock(),
            audit_engine=Mock(),
            governance=Mock(),
        )
        assert count == 6
        assert engine.registry.count == 6

    def test_registers_only_provided(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        count = register_builtin_skills(
            engine,
            invoice_service=Mock(),
        )
        assert count == 1
        assert engine.registry.get("invoice_report") is not None
        assert engine.registry.get("payment_report") is None

    def test_registers_none_when_no_services(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        count = register_builtin_skills(engine)
        assert count == 0
