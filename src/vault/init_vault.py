"""Vault initialization module - creates folder structure and template files."""

from pathlib import Path
import shutil


# Workflow folders that must exist in the vault
WORKFLOW_FOLDERS = [
    "Needs_Action",
    "In_Progress",
    "Pending_Approval",
    "Approved",
    "Done",
    "Logs",
]

# Gold Tier vault directories for financial and business operations
GOLD_TIER_FOLDERS = [
    "financials/invoices/draft",
    "financials/invoices/sent",
    "financials/invoices/paid",
    "financials/invoices/overdue",
    "financials/invoices/cancelled",
    "financials/payments/pending",
    "financials/payments/processing",
    "financials/payments/completed",
    "financials/payments/failed",
    "financials/payments/refunded",
    "financials/payments/cancelled",
    "financials/reconciliation/daily",
    "financials/reconciliation/monthly",
    "financials/reconciliation/reports",
    "communications/emails/incoming",
    "communications/emails/outgoing",
    "communications/emails/archived",
    "communications/emails/escalated",
    "communications/social_media/posts",
    "communications/social_media/comments",
    "communications/social_media/mentions",
    "communications/social_media/engagements",
    "communications/client_records/active",
    "communications/client_records/inactive",
    "communications/client_records/sensitive",
    "subscriptions/active",
    "subscriptions/trial",
    "subscriptions/suspended",
    "subscriptions/cancelled",
    "subscriptions/billing/pending",
    "subscriptions/billing/successful",
    "subscriptions/billing/failed",
    "subscriptions/billing/adjustments",
    "audit_logs/daily",
    "audit_logs/weekly",
    "audit_logs/critical",
    "audit_logs/security",
    "governance/approvals/pending",
    "governance/approvals/approved",
    "governance/approvals/rejected",
    "governance/approvals/expired",
    "governance/policies",
]


def init_vault(vault_path: str | Path) -> dict:
    """
    Initialize the Obsidian vault with required folder structure and template files.

    Args:
        vault_path: Path to the vault root directory

    Returns:
        dict with 'created_folders', 'created_files', 'errors' lists
    """
    vault_path = Path(vault_path)
    result = {
        "created_folders": [],
        "created_files": [],
        "skipped": [],
        "errors": [],
    }

    # Create vault root if it doesn't exist
    if not vault_path.exists():
        try:
            vault_path.mkdir(parents=True)
            result["created_folders"].append(str(vault_path))
        except OSError as e:
            result["errors"].append(f"Failed to create vault root: {e}")
            return result

    # Create workflow folders
    for folder_name in WORKFLOW_FOLDERS:
        folder_path = vault_path / folder_name
        if folder_path.exists():
            result["skipped"].append(str(folder_path))
        else:
            try:
                folder_path.mkdir(parents=True)
                result["created_folders"].append(str(folder_path))
            except OSError as e:
                result["errors"].append(f"Failed to create {folder_name}: {e}")

    # Copy template files
    templates_dir = Path(__file__).parent / "templates"

    # Dashboard.md
    dashboard_src = templates_dir / "Dashboard.md"
    dashboard_dst = vault_path / "Dashboard.md"
    if dashboard_dst.exists():
        result["skipped"].append(str(dashboard_dst))
    elif dashboard_src.exists():
        try:
            shutil.copy(dashboard_src, dashboard_dst)
            result["created_files"].append(str(dashboard_dst))
        except OSError as e:
            result["errors"].append(f"Failed to copy Dashboard.md: {e}")
    else:
        result["errors"].append(f"Template not found: {dashboard_src}")

    # Company_Handbook.md
    handbook_src = templates_dir / "Company_Handbook.md"
    handbook_dst = vault_path / "Company_Handbook.md"
    if handbook_dst.exists():
        result["skipped"].append(str(handbook_dst))
    elif handbook_src.exists():
        try:
            shutil.copy(handbook_src, handbook_dst)
            result["created_files"].append(str(handbook_dst))
        except OSError as e:
            result["errors"].append(f"Failed to copy Company_Handbook.md: {e}")
    else:
        result["errors"].append(f"Template not found: {handbook_src}")

    return result


def init_gold_tier_vault(vault_path: str | Path) -> dict:
    """
    Initialize Gold Tier vault directories for financial and business operations.

    Args:
        vault_path: Path to the vault root directory

    Returns:
        dict with 'created_folders', 'skipped', 'errors' lists
    """
    vault_path = Path(vault_path)
    result = {"created_folders": [], "skipped": [], "errors": []}

    if not vault_path.exists():
        result["errors"].append(f"Vault root does not exist: {vault_path}")
        return result

    for folder_rel in GOLD_TIER_FOLDERS:
        folder_path = vault_path / folder_rel
        if folder_path.exists():
            result["skipped"].append(str(folder_path))
        else:
            try:
                folder_path.mkdir(parents=True)
                result["created_folders"].append(str(folder_path))
            except OSError as e:
                result["errors"].append(f"Failed to create {folder_rel}: {e}")

    return result


def validate_vault(vault_path: str | Path) -> dict:
    """
    Validate that a vault has the required structure.

    Args:
        vault_path: Path to the vault root directory

    Returns:
        dict with 'valid' bool, 'missing_folders', 'missing_files' lists
    """
    vault_path = Path(vault_path)
    result = {
        "valid": True,
        "missing_folders": [],
        "missing_files": [],
    }

    if not vault_path.exists():
        result["valid"] = False
        result["missing_folders"].append(str(vault_path))
        return result

    # Check workflow folders
    for folder_name in WORKFLOW_FOLDERS:
        folder_path = vault_path / folder_name
        if not folder_path.exists():
            result["valid"] = False
            result["missing_folders"].append(folder_name)

    # Check required files
    required_files = ["Dashboard.md", "Company_Handbook.md"]
    for file_name in required_files:
        file_path = vault_path / file_name
        if not file_path.exists():
            result["valid"] = False
            result["missing_files"].append(file_name)

    return result
