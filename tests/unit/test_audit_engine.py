"""Unit tests for the Weekly Audit Engine."""

import json
from datetime import datetime, date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from src.audit.audit_engine import AuditEngine, AuditReport, KPIResult


@pytest.fixture
def vault(tmp_path):
    """Set up a minimal vault structure for audit tests."""
    dirs = [
        "financials/invoices/draft",
        "financials/invoices/sent",
        "financials/invoices/paid",
        "financials/invoices/overdue",
        "financials/payments/completed",
        "financials/payments/failed",
        "subscriptions/active",
        "subscriptions/suspended",
        "audit_logs/daily",
        "audit_logs/critical",
        "audit_logs/weekly",
        "governance/approvals/pending",
    ]
    for d in dirs:
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    return tmp_path


@pytest.fixture
def engine(vault):
    return AuditEngine(vault_path=vault)


# ── helpers ──────────────────────────────────────────────

def _write_invoice(vault, status, invoice_id, total, **extra):
    data = {"invoice_id": invoice_id, "total_amount": str(total), **extra}
    fp = vault / "financials" / "invoices" / status / f"{invoice_id}.json"
    fp.write_text(json.dumps(data), encoding="utf-8")


def _write_payment(vault, status, payment_id, amount, **extra):
    data = {"payment_id": payment_id, "net_amount": str(amount), **extra}
    fp = vault / "financials" / "payments" / status / f"{payment_id}.json"
    fp.write_text(json.dumps(data), encoding="utf-8")


def _write_subscription(vault, status, sub_id, amount, currency="USD"):
    data = {"subscription_id": sub_id, "amount": amount, "currency": currency}
    fp = vault / "subscriptions" / status / f"{sub_id}.json"
    fp.write_text(json.dumps(data), encoding="utf-8")


def _write_daily_log(vault, prefix, entries, log_dir="daily", day_offset=0):
    target = vault / "audit_logs" / log_dir
    target.mkdir(parents=True, exist_ok=True)
    log_date = (date.today() - timedelta(days=day_offset)).isoformat()
    fp = target / f"{prefix}-{log_date}.jsonl"
    with open(fp, "a", encoding="utf-8") as f:
        for entry in entries:
            f.write(json.dumps(entry) + "\n")


# ── Financial KPI tests ─────────────────────────────────


class TestFinancialKPIs:
    def test_invoiced_total(self, engine, vault):
        _write_invoice(vault, "sent", "INV-001", "1000.00")
        _write_invoice(vault, "paid", "INV-002", "2000.00")
        report = engine.run_weekly_audit()
        invoiced_kpi = next(k for k in report.kpis if k.name == "Total Invoiced")
        assert Decimal(invoiced_kpi.value) == Decimal("3000.00")

    def test_collected_total(self, engine, vault):
        _write_payment(vault, "completed", "PAY-001", "500.00")
        _write_payment(vault, "completed", "PAY-002", "300.00")
        report = engine.run_weekly_audit()
        collected_kpi = next(k for k in report.kpis if k.name == "Total Collected")
        assert Decimal(collected_kpi.value) == Decimal("800.00")

    def test_overdue_count(self, engine, vault):
        _write_invoice(vault, "overdue", "INV-OD1", "100.00")
        _write_invoice(vault, "overdue", "INV-OD2", "200.00")
        report = engine.run_weekly_audit()
        overdue_kpi = next(k for k in report.kpis if k.name == "Overdue Invoices")
        assert overdue_kpi.value == 2
        assert overdue_kpi.status == "warning"

    def test_failed_payments_critical(self, engine, vault):
        for i in range(5):
            _write_payment(vault, "failed", f"PAY-F{i}", "100.00")
        report = engine.run_weekly_audit()
        failed_kpi = next(k for k in report.kpis if k.name == "Failed Payments")
        assert failed_kpi.value == 5
        assert failed_kpi.status == "critical"

    def test_collection_rate_warning(self, engine, vault):
        _write_invoice(vault, "sent", "INV-S1", "1000.00")
        _write_payment(vault, "completed", "PAY-C1", "600.00")
        report = engine.run_weekly_audit()
        rate_kpi = next((k for k in report.kpis if k.name == "Collection Rate"), None)
        if rate_kpi:
            assert rate_kpi.status == "warning"

    def test_empty_vault_runs_cleanly(self, engine):
        report = engine.run_weekly_audit()
        assert report.overall_status == "healthy"
        assert len(report.kpis) > 0


# ── Operational KPI tests ────────────────────────────────


class TestOperationalKPIs:
    def test_error_count_from_logs(self, engine, vault):
        entries = [{"error": "test"} for _ in range(15)]
        _write_daily_log(vault, "errors", entries, day_offset=0)
        report = engine.run_weekly_audit()
        error_kpi = next(k for k in report.kpis if k.name == "Weekly Errors")
        assert error_kpi.value == 15
        assert error_kpi.status == "warning"

    def test_escalation_count(self, engine, vault):
        entries = [{"level": "emergency"}]
        _write_daily_log(vault, "escalations", entries, day_offset=0)
        report = engine.run_weekly_audit()
        esc_kpi = next(k for k in report.kpis if k.name == "Escalations")
        assert esc_kpi.value == 1
        assert esc_kpi.status == "ok"

    def test_mode_transitions(self, engine, vault):
        entries = [{"from": "normal", "to": "degraded"}]
        _write_daily_log(vault, "mode-transitions", entries, log_dir="critical", day_offset=0)
        report = engine.run_weekly_audit()
        mt_kpi = next(k for k in report.kpis if k.name == "Mode Transitions")
        assert mt_kpi.value == 1
        assert mt_kpi.status == "warning"


# ── Governance KPI tests ─────────────────────────────────


class TestGovernanceKPIs:
    def test_pending_approvals_count(self, engine, vault):
        for i in range(6):
            fp = vault / "governance" / "approvals" / "pending" / f"APRQ-{i}.json"
            fp.write_text(json.dumps({"request_id": f"APRQ-{i}"}), encoding="utf-8")
        report = engine.run_weekly_audit()
        pa_kpi = next(k for k in report.kpis if k.name == "Pending Approvals")
        assert pa_kpi.value == 6
        assert pa_kpi.status == "warning"

    def test_fraud_alerts_count(self, engine, vault):
        entries = [{"event_type": "fraud_alert"}, {"event_type": "other"}, {"event_type": "fraud_alert"}]
        _write_daily_log(vault, "governance", entries, day_offset=0)
        report = engine.run_weekly_audit()
        fraud_kpi = next(k for k in report.kpis if k.name == "Fraud Alerts")
        assert fraud_kpi.value == 2
        assert fraud_kpi.status == "warning"


# ── Waste detection tests ────────────────────────────────


class TestWasteDetection:
    def test_suspended_subscription_detected(self, engine, vault):
        _write_subscription(vault, "suspended", "SUB-001", 99.99)
        report = engine.run_weekly_audit()
        assert len(report.waste_detections) == 1
        assert report.waste_detections[0]["type"] == "Suspended Subscription"

    def test_stale_draft_invoice_detected(self, engine, vault):
        old_date = (datetime.now() - timedelta(days=10)).isoformat()
        _write_invoice(vault, "draft", "INV-STALE", "500.00", created_at=old_date)
        report = engine.run_weekly_audit()
        stale = [w for w in report.waste_detections if w["type"] == "Stale Draft Invoice"]
        assert len(stale) == 1

    def test_recent_draft_not_flagged(self, engine, vault):
        recent = datetime.now().isoformat()
        _write_invoice(vault, "draft", "INV-NEW", "500.00", created_at=recent)
        report = engine.run_weekly_audit()
        stale = [w for w in report.waste_detections if w["type"] == "Stale Draft Invoice"]
        assert len(stale) == 0


# ── Compliance verification tests ────────────────────────


class TestComplianceVerification:
    def test_payment_ref_completeness_passes(self, engine, vault):
        _write_invoice(vault, "paid", "INV-P1", "100", payment_reference="PAY-001")
        report = engine.run_weekly_audit()
        ref_check = next(
            (c for c in report.compliance_checks if c["check"] == "Payment Reference Completeness"),
            None,
        )
        assert ref_check is not None
        assert ref_check["passed"] is True

    def test_payment_ref_completeness_fails(self, engine, vault):
        _write_invoice(vault, "paid", "INV-P1", "100")  # no payment_reference
        report = engine.run_weekly_audit()
        ref_check = next(
            (c for c in report.compliance_checks if c["check"] == "Payment Reference Completeness"),
            None,
        )
        assert ref_check is not None
        assert ref_check["passed"] is False

    def test_transaction_id_completeness(self, engine, vault):
        _write_payment(vault, "completed", "PAY-C1", "200", transaction_id="TXN-123")
        report = engine.run_weekly_audit()
        txn_check = next(
            (c for c in report.compliance_checks if c["check"] == "Transaction ID Completeness"),
            None,
        )
        assert txn_check is not None
        assert txn_check["passed"] is True


# ── Report generation tests ──────────────────────────────


class TestReportGeneration:
    def test_report_saved_as_json_and_md(self, engine, vault):
        report = engine.run_weekly_audit()
        weekly_dir = vault / "audit_logs" / "weekly"
        json_files = list(weekly_dir.glob("audit-*.json"))
        md_files = list(weekly_dir.glob("audit-*.md"))
        assert len(json_files) == 1
        assert len(md_files) == 1

    def test_markdown_contains_kpi_table(self, engine, vault):
        _write_invoice(vault, "sent", "INV-1", "1000")
        report = engine.run_weekly_audit()
        md = report.to_markdown()
        assert "Weekly Audit Report" in md
        assert "Key Performance Indicators" in md
        assert "Total Invoiced" in md

    def test_overall_status_critical(self):
        report = AuditReport(
            period_start=date.today() - timedelta(days=7),
            period_end=date.today(),
            kpis=[KPIResult(name="Test", value=99, status="critical")],
        )
        assert report.overall_status == "critical"

    def test_overall_status_healthy_when_all_ok(self):
        report = AuditReport(
            period_start=date.today() - timedelta(days=7),
            period_end=date.today(),
            kpis=[KPIResult(name="Test", value=0, status="ok")],
        )
        assert report.overall_status == "healthy"

    def test_recommendations_generated_for_critical(self, engine, vault):
        for i in range(8):
            _write_invoice(vault, "overdue", f"INV-OD{i}", "100")
        report = engine.run_weekly_audit()
        assert any("overdue" in r.lower() for r in report.recommendations)
