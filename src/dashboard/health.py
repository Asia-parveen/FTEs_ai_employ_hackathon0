"""System health checker - checks watcher status and error counts."""

from pathlib import Path
from datetime import datetime
from dataclasses import dataclass
import json


@dataclass
class HealthStatus:
    """System health status."""

    email_watcher_status: str
    email_watcher_icon: str
    last_check_time: str | None
    errors_today: int
    tasks_processed_today: int

    def format_watcher_line(self) -> str:
        """Format email watcher status line."""
        if self.last_check_time:
            return f"Last check {self.last_check_time} {self.email_watcher_icon}"
        return f"{self.email_watcher_status} {self.email_watcher_icon}"


def get_health_status(
    vault_path: str | Path,
    tracker_path: str | Path | None = None,
) -> HealthStatus:
    """
    Get system health status.

    Args:
        vault_path: Path to vault root
        tracker_path: Path to .processed_emails.json

    Returns:
        HealthStatus object
    """
    vault_path = Path(vault_path)

    # Check email watcher status from tracker
    last_check = None
    watcher_status = "Not yet run"
    watcher_icon = "[!]"  # ASCII-safe icons for Windows console compatibility

    if tracker_path:
        tracker_path = Path(tracker_path)
    else:
        # Default location
        tracker_path = Path(".processed_emails.json")

    if tracker_path.exists():
        try:
            with open(tracker_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            last_check_str = data.get("last_check")
            if last_check_str:
                last_check_dt = datetime.fromisoformat(last_check_str)
                last_check = last_check_dt.strftime("%I:%M %p")
                watcher_status = f"Last check {last_check}"
                watcher_icon = "[OK]"
        except (json.JSONDecodeError, OSError, ValueError):
            watcher_status = "Tracker error"
            watcher_icon = "[ERR]"

    # Count errors from today's log
    errors_today = _count_errors_today(vault_path)

    # Count tasks processed today
    tasks_processed = _count_tasks_processed_today(vault_path)

    return HealthStatus(
        email_watcher_status=watcher_status,
        email_watcher_icon=watcher_icon,
        last_check_time=last_check,
        errors_today=errors_today,
        tasks_processed_today=tasks_processed,
    )


def _count_errors_today(vault_path: Path) -> int:
    """Count error entries in today's log."""
    from datetime import date

    today_str = date.today().strftime("%Y-%m-%d")
    log_path = vault_path / "Logs" / f"{today_str}.md"

    if not log_path.exists():
        return 0

    try:
        content = log_path.read_text(encoding="utf-8")
        return content.count("— Error")
    except OSError:
        return 0


def _count_tasks_processed_today(vault_path: Path) -> int:
    """Count task processed entries in today's log."""
    from datetime import date

    today_str = date.today().strftime("%Y-%m-%d")
    log_path = vault_path / "Logs" / f"{today_str}.md"

    if not log_path.exists():
        return 0

    try:
        content = log_path.read_text(encoding="utf-8")
        return content.count("— Task Processed")
    except OSError:
        return 0
