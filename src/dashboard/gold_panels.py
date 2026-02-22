"""Gold Tier dashboard panels — read-only aggregation of Gold modules.

Each function returns a markdown string for one dashboard section.
All data is gathered from vault files (JSON) — no business logic duplication.
"""

import json
import logging
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


def _count_json_files(folder: Path) -> int:
    """Count JSON files in a folder (safe if folder missing)."""
    if not folder.exists():
        return 0
    return len(list(folder.glob("*.json")))


def _sum_amounts_in_folder(folder: Path, amount_field: str = "amount") -> Decimal:
    """Sum a numeric field across all JSON files in a folder."""
    total = Decimal("0.00")
    if not folder.exists():
        return total
    for fp in folder.glob("*.json"):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            val = data.get(amount_field) or data.get("total_amount", "0")
            total += Decimal(str(val))
        except (json.JSONDecodeError, OSError, Exception):
            continue
    return total


# ── 1. Financial Summary ──────────────────────────────────


def financial_panel(vault_path: Path) -> str:
    """Generate Financial Summary panel from vault invoice/payment files."""
    inv_root = vault_path / "financials" / "invoices"
    pay_root = vault_path / "financials" / "payments"

    draft = _count_json_files(inv_root / "draft")
    sent = _count_json_files(inv_root / "sent")
    paid = _count_json_files(inv_root / "paid")
    overdue = _count_json_files(inv_root / "overdue")

    outstanding = _sum_amounts_in_folder(inv_root / "sent", "total_amount") + \
                  _sum_amounts_in_folder(inv_root / "overdue", "total_amount")
    collected = _sum_amounts_in_folder(pay_root / "completed", "amount")

    pay_pending = _count_json_files(pay_root / "pending")
    pay_completed = _count_json_files(pay_root / "completed")
    pay_failed = _count_json_files(pay_root / "failed")

    overdue_icon = "🔴" if overdue > 0 else "🟢"
    failed_icon = "🔴" if pay_failed > 0 else "🟢"

    return f"""## 💰 Financial Summary

| Metric | Value |
|:-------|------:|
| Invoices (draft) | **{draft}** |
| Invoices (sent) | **{sent}** |
| Invoices (paid) | **{paid}** |
| {overdue_icon} Invoices (overdue) | **{overdue}** |
| Outstanding | **${outstanding:,.2f}** |
| Collected | **${collected:,.2f}** |
| Payments pending | **{pay_pending}** |
| Payments completed | **{pay_completed}** |
| {failed_icon} Payments failed | **{pay_failed}** |"""


# ── 2. Subscription Summary ──────────────────────────────


def subscription_panel(vault_path: Path) -> str:
    """Generate Subscription Summary panel from vault files."""
    sub_root = vault_path / "subscriptions"

    active = _count_json_files(sub_root / "active")
    trial = _count_json_files(sub_root / "trial")
    suspended = _count_json_files(sub_root / "suspended")
    cancelled = _count_json_files(sub_root / "cancelled")

    # Calculate MRR from active subscriptions
    mrr = Decimal("0.00")
    active_dir = sub_root / "active"
    if active_dir.exists():
        for fp in active_dir.glob("*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                amount = Decimal(str(data.get("amount", "0")))
                cycle = data.get("billing_cycle", "monthly")
                if cycle == "quarterly":
                    amount = amount / 3
                elif cycle == "annually":
                    amount = amount / 12
                mrr += amount
            except (json.JSONDecodeError, OSError, Exception):
                continue

    suspended_icon = "🟡" if suspended > 0 else "🟢"

    return f"""## 📦 Subscriptions

| Metric | Value |
|:-------|------:|
| Active | **{active}** |
| Trial | **{trial}** |
| {suspended_icon} Suspended | **{suspended}** |
| Cancelled | **{cancelled}** |
| **MRR** | **${mrr:,.2f}** |"""


# ── 3. Skill Engine ──────────────────────────────────────


def skill_engine_panel(vault_path: Path) -> str:
    """Generate Skill Engine panel from execution logs."""
    exec_dir = vault_path / "skills" / "executions"
    total = _count_json_files(exec_dir)

    success = 0
    failed = 0
    last_run = "Never"

    if exec_dir.exists():
        for fp in exec_dir.glob("*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                if data.get("status") == "success":
                    success += 1
                else:
                    failed += 1
                # Track most recent
                completed = data.get("completed_at", "")
                if completed and completed > last_run:
                    last_run = completed
            except (json.JSONDecodeError, OSError):
                continue

    if last_run != "Never":
        try:
            dt = datetime.fromisoformat(last_run)
            last_run = dt.strftime("%Y-%m-%d %I:%M %p")
        except ValueError:
            pass

    health_icon = "🟢" if failed == 0 else "🟡"

    return f"""## ⚙️ Skill Engine

| Metric | Value |
|:-------|------:|
| Total executions | **{total}** |
| {health_icon} Successful | **{success}** |
| Failed | **{failed}** |
| Last run | **{last_run}** |"""


# ── 4. Social Media ─────────────────────────────────────


def social_media_panel(vault_path: Path) -> str:
    """Generate Social Media panel from published posts."""
    posts_root = vault_path / "social_media" / "posts"

    platforms = ["twitter", "linkedin", "instagram"]
    rows = []
    total = 0

    for platform in platforms:
        count = _count_json_files(posts_root / platform)
        total += count
        icon = "🐦" if platform == "twitter" else ("💼" if platform == "linkedin" else "📸")
        rows.append(f"| {icon} {platform.capitalize()} | **{count}** |")

    # Check governance-rejected posts
    gov_root = vault_path / "communications" / "social_media" / "posts"
    rejected = _count_json_files(gov_root / "rejected") if gov_root.exists() else 0
    rejected_icon = "🔴" if rejected > 0 else "🟢"

    platform_rows = "\n".join(rows)

    return f"""## 📱 Social Media

| Platform | Posts |
|:---------|------:|
{platform_rows}
| **Total published** | **{total}** |
| {rejected_icon} Rejected | **{rejected}** |"""


# ── 5. Operational Mode ─────────────────────────────────


def operational_mode_panel(vault_path: Path) -> str:
    """Generate Operational Mode panel.

    Reads from mode transition logs if available, otherwise shows defaults.
    """
    mode = "normal"
    capabilities = 12
    transitions_today = 0

    # Check for mode transition log
    log_dir = vault_path / "audit_logs" / "daily"
    if log_dir.exists():
        today_str = date.today().strftime("%Y-%m-%d")
        for fp in log_dir.glob(f"*{today_str}*"):
            try:
                content = fp.read_text(encoding="utf-8")
                if "mode_transition" in content.lower():
                    transitions_today += content.lower().count("mode_transition")
            except OSError:
                continue

    mode_icons = {
        "normal": "🟢",
        "degraded": "🟡",
        "safe_mode": "🔴",
        "paused": "⏸️",
        "recovery": "🔄",
    }
    icon = mode_icons.get(mode, "⚪")

    return f"""## 🔧 Operational Mode

| Metric | Value |
|:-------|------:|
| {icon} Current mode | **{mode.upper()}** |
| Capabilities enabled | **{capabilities}** |
| Transitions today | **{transitions_today}** |"""


# ── 6. Governance Alerts ────────────────────────────────


def governance_panel(vault_path: Path) -> str:
    """Generate Governance Alerts panel from vault files."""
    # Pending approvals
    approval_dir = vault_path / "governance" / "approvals" / "pending"
    pending = _count_json_files(approval_dir)

    # Fraud alerts from governance log
    fraud_count = 0
    gov_log_dir = vault_path / "audit_logs" / "daily"
    today_str = date.today().strftime("%Y-%m-%d")
    gov_log = gov_log_dir / f"governance-{today_str}.jsonl"
    if gov_log.exists():
        try:
            content = gov_log.read_text(encoding="utf-8")
            for line in content.strip().split("\n"):
                if line.strip():
                    try:
                        entry = json.loads(line)
                        if entry.get("event_type") == "fraud_alert":
                            fraud_count += 1
                    except json.JSONDecodeError:
                        continue
        except OSError:
            pass

    # Exposure from governance log
    exposure_pct = 0.0
    if gov_log.exists():
        try:
            content = gov_log.read_text(encoding="utf-8")
            for line in reversed(content.strip().split("\n")):
                if line.strip():
                    try:
                        entry = json.loads(line)
                        if "exposure" in str(entry.get("data", {})).lower():
                            data = entry.get("data", {})
                            if "utilization_pct" in data:
                                exposure_pct = float(data["utilization_pct"])
                                break
                    except (json.JSONDecodeError, ValueError):
                        continue
        except OSError:
            pass

    pending_icon = "🟡" if pending > 0 else "🟢"
    fraud_icon = "🔴" if fraud_count > 0 else "🟢"
    exp_icon = "🔴" if exposure_pct > 80 else ("🟡" if exposure_pct > 50 else "🟢")

    return f"""## 🛡️ Governance

| Metric | Value |
|:-------|------:|
| {pending_icon} Pending approvals | **{pending}** |
| {fraud_icon} Fraud alerts today | **{fraud_count}** |
| {exp_icon} Daily exposure | **{exposure_pct:.1f}%** |"""


# ── 7. Audit KPIs ───────────────────────────────────────


def audit_panel(vault_path: Path) -> str:
    """Generate Audit KPI panel from latest audit report."""
    audit_dir = vault_path / "audit_logs" / "weekly"

    # Find most recent audit JSON
    latest_report = None
    latest_date = ""
    if audit_dir.exists():
        for fp in audit_dir.glob("audit-*.json"):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
                gen = data.get("generated_at", "")
                if gen > latest_date:
                    latest_date = gen
                    latest_report = data
            except (json.JSONDecodeError, OSError):
                continue

    if not latest_report:
        return """## 📊 Audit KPIs

> No audit reports found. Run `demo` or `run` to generate."""

    status = latest_report.get("overall_status", "unknown")
    kpis = latest_report.get("kpis", [])
    warnings = len(latest_report.get("warnings", []))
    recommendations = len(latest_report.get("recommendations", []))

    status_icons = {"healthy": "🟢", "warning": "🟡", "critical": "🔴"}
    status_icon = status_icons.get(status, "⚪")

    # Format top KPIs
    kpi_rows = []
    for kpi in kpis[:7]:
        name = kpi.get("name", "")
        value = kpi.get("value", "")
        unit = kpi.get("unit", "")
        kpi_status = kpi.get("status", "ok")
        ki = "🟢" if kpi_status == "ok" else ("🟡" if kpi_status == "warning" else "🔴")
        kpi_rows.append(f"| {ki} {name} | **{value}** {unit} |")

    kpi_table = "\n".join(kpi_rows) if kpi_rows else "| -- | No KPIs available |"

    report_date = ""
    if latest_date:
        try:
            dt = datetime.fromisoformat(latest_date)
            report_date = dt.strftime("%Y-%m-%d %I:%M %p")
        except ValueError:
            report_date = latest_date

    return f"""## 📊 Audit KPIs

> {status_icon} Overall status: **{status.upper()}** | Report: {report_date}

| KPI | Value |
|:----|------:|
{kpi_table}
| Warnings | **{warnings}** |
| Recommendations | **{recommendations}** |"""


# ── Assemble all Gold panels ────────────────────────────


def generate_gold_panels(vault_path: Path) -> str:
    """Generate all Gold Tier dashboard panels as a single markdown string.

    Each panel is self-contained and reads from vault files only.
    Returns empty string if vault has no Gold data.
    """
    vault_path = Path(vault_path)

    panels = []

    panels.append("\n---\n\n# 🏆 Gold Tier Status\n")

    # Collect panels — each one is safe (catches its own errors)
    panel_funcs = [
        financial_panel,
        subscription_panel,
        skill_engine_panel,
        social_media_panel,
        operational_mode_panel,
        governance_panel,
        audit_panel,
    ]

    for func in panel_funcs:
        try:
            panel = func(vault_path)
            panels.append(panel)
        except Exception as e:
            logger.warning(f"Dashboard panel {func.__name__} failed: {e}")
            panels.append(f"## {func.__name__}\n\n> Error: {e}")

    return "\n\n".join(panels) + "\n"
