"""Dashboard updater - regenerates Dashboard.md with current status."""

from pathlib import Path
from datetime import datetime

from .counter import get_folder_counts, FolderCounts
from .activity import extract_recent_activity, ActivityEntry
from .health import get_health_status, HealthStatus

# Color scheme using Obsidian callout types and emoji indicators
# Each status maps to: (emoji, callout_type, label, bar_char)
STATUS_THEME = {
    "needs_action":      ("🔵", "info",     "NEW",     "🟦"),
    "in_progress":       ("🟣", "example",  "ACTIVE",  "🟪"),
    "pending_approval":  ("🟡", "warning",  "WAITING", "🟨"),
    "approved":          ("🟠", "failure",  "READY",   "🟧"),
    "done_today":        ("🟢", "success",  "DONE",    "🟩"),
}


def update_dashboard(
    vault_path: str | Path,
    tracker_path: str | Path | None = None,
    include_gold: bool = True,
) -> Path:
    """
    Regenerate Dashboard.md with current status.

    Args:
        vault_path: Path to vault root
        tracker_path: Path to .processed_emails.json
        include_gold: If True, append Gold Tier panels (default: True)

    Returns:
        Path to updated Dashboard.md
    """
    vault_path = Path(vault_path)
    dashboard_path = vault_path / "Dashboard.md"

    # Gather data
    counts = get_folder_counts(vault_path)
    activity = extract_recent_activity(vault_path, max_entries=10)
    health = get_health_status(vault_path, tracker_path)

    # Generate content
    content = generate_dashboard_content(counts, activity, health)

    # Append Gold Tier panels if enabled
    if include_gold:
        try:
            from .gold_panels import generate_gold_panels
            gold_content = generate_gold_panels(vault_path)
            if gold_content:
                content = content.rstrip() + "\n\n" + gold_content
        except Exception:
            pass  # Graceful fallback — Bronze dashboard still works

    # Write file
    dashboard_path.write_text(content, encoding="utf-8")

    return dashboard_path


def _status_bar(count: int, status_key: str, max_display: int = 15) -> str:
    """Build a colored status bar using emoji squares.

    Args:
        count: Number of items
        status_key: Key into STATUS_THEME for the bar character
        max_display: Max blocks to show before overflow (+N)

    Returns:
        Colored bar string or dim dash for zero
    """
    if count == 0:
        return "~"
    bar_char = STATUS_THEME.get(status_key, ("", "", "", "|"))[3]
    blocks = min(count, max_display)
    overflow = f" **+{count - max_display}**" if count > max_display else ""
    return bar_char * blocks + overflow


def _status_label(count: int, status_key: str) -> str:
    """Return the colored emoji + bold label when count > 0, else dim dash."""
    if count == 0:
        return "~"
    emoji, _, label, _ = STATUS_THEME[status_key]
    return f"{emoji} **{label}**"


def generate_dashboard_content(
    counts: FolderCounts,
    activity: list[ActivityEntry],
    health: HealthStatus,
) -> str:
    """Generate markdown content for Dashboard.md."""
    now = datetime.now()
    timestamp = now.strftime("%Y-%m-%d %I:%M %p")

    # Build activity rows
    if activity:
        activity_rows = "\n".join(entry.to_table_row() for entry in activity)
    else:
        activity_rows = "| -- | No activity yet |"

    # Pending approval alert (prominent yellow/orange callout)
    pending_alert = ""
    if counts.pending_approval > 0:
        pending_alert = (
            "\n"
            f"> [!warning] 🟡 **{counts.pending_approval} task(s) awaiting your approval!**\n"
            "> Review tasks in `Pending_Approval/` folder.\n"
            "> Move to `Approved/` to approve or `Done/` to reject.\n"
            "\n"
        )

    # Health status icon
    health_icon = "🟢" if health.errors_today == 0 else "🔴"
    watcher_icon = "🟢" if health.last_check_time else "⚪"

    # Summary line with colored indicators
    total_active = counts.needs_action + counts.in_progress + counts.pending_approval + counts.approved
    summary = (
        f"> **Active**: {total_active} "
        f"| **Done Today**: {counts.done_today} "
        f"| **Total Done**: {counts.done_total} "
        f"| **Health**: {health_icon}"
    )

    content = f"""# 📊 Digital FTE Dashboard

**Last Updated**: {timestamp}

{summary}
{pending_alert}
---

## 📋 Task Status

| Status | Folder | Count | Visual |
|:-------|:-------|------:|:-------|
| {_status_label(counts.needs_action, "needs_action")} | Needs Action | **{counts.needs_action}** | {_status_bar(counts.needs_action, "needs_action")} |
| {_status_label(counts.in_progress, "in_progress")} | In Progress | **{counts.in_progress}** | {_status_bar(counts.in_progress, "in_progress")} |
| {_status_label(counts.pending_approval, "pending_approval")} | Pending Approval | **{counts.pending_approval}** | {_status_bar(counts.pending_approval, "pending_approval")} |
| {_status_label(counts.approved, "approved")} | Approved | **{counts.approved}** | {_status_bar(counts.approved, "approved")} |
| {_status_label(counts.done_today, "done_today")} | Done (today) | **{counts.done_today}** | {_status_bar(counts.done_today, "done_today")} |
| ⬜ | Done (total) | **{counts.done_total}** | |

---

## 🕐 Recent Activity

| Time | Event |
|:-----|:------|
{activity_rows}

---

## 🏥 System Health

| Metric | Status |
|:-------|:-------|
| {watcher_icon} **Email Watcher** | {health.format_watcher_line()} |
| {"🟢" if health.errors_today == 0 else "🔴"} **Errors Today** | {"None" if health.errors_today == 0 else f"**{health.errors_today}**"} |
| 📨 **Tasks Processed Today** | **{health.tasks_processed_today}** |

---

> [!info] Legend
> 🔵 Needs Action  &nbsp; 🟣 In Progress  &nbsp; 🟡 Pending Approval  &nbsp; 🟠 Approved  &nbsp; 🟢 Done

---
*Auto-generated by Digital FTE. Do not edit manually.*
"""

    return content


def run_dashboard_update(
    vault_path: str | Path,
    tracker_path: str | Path | None = None,
) -> dict:
    """
    Convenience function to update dashboard and return status.

    Args:
        vault_path: Path to vault root
        tracker_path: Path to .processed_emails.json

    Returns:
        dict with 'success', 'dashboard_path', 'counts'
    """
    try:
        vault_path = Path(vault_path)
        counts = get_folder_counts(vault_path)
        dashboard_path = update_dashboard(vault_path, tracker_path)

        return {
            "success": True,
            "dashboard_path": str(dashboard_path),
            "counts": counts.to_dict(),
        }
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }
