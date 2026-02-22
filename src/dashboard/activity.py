"""Recent activity extractor - reads from today's log file."""

from pathlib import Path
from datetime import datetime, date
from dataclasses import dataclass
import re


@dataclass
class ActivityEntry:
    """A single activity entry."""

    time: str
    event: str

    def to_table_row(self) -> str:
        """Format as markdown table row."""
        return f"| {self.time} | {self.event} |"


def get_todays_log_path(vault_path: str | Path) -> Path:
    """Get path to today's log file."""
    vault_path = Path(vault_path)
    today_str = date.today().strftime("%Y-%m-%d")
    return vault_path / "Logs" / f"{today_str}.md"


def extract_recent_activity(
    vault_path: str | Path,
    max_entries: int = 10,
) -> list[ActivityEntry]:
    """
    Extract recent activity from today's log file.

    Args:
        vault_path: Path to vault root
        max_entries: Maximum entries to return

    Returns:
        List of ActivityEntry objects (most recent first)
    """
    log_path = get_todays_log_path(vault_path)

    if not log_path.exists():
        return []

    try:
        content = log_path.read_text(encoding="utf-8")
    except OSError:
        return []

    entries = []

    # Pattern to match log entries: ## HH:MM:SS — Event Type
    pattern = r"## (\d{2}:\d{2}:\d{2}) — (.+?)(?:\n|$)"
    matches = re.findall(pattern, content)

    for time_str, event_type in matches:
        # Convert 24h time to short format
        try:
            time_obj = datetime.strptime(time_str, "%H:%M:%S")
            short_time = time_obj.strftime("%H:%M")
        except ValueError:
            short_time = time_str[:5]

        # Create summary event description
        event_desc = _summarize_event(event_type, content, time_str)
        entries.append(ActivityEntry(time=short_time, event=event_desc))

    # Return most recent first, limited to max_entries
    entries.reverse()
    return entries[:max_entries]


def _summarize_event(event_type: str, content: str, time_str: str) -> str:
    """Create a short summary of the event."""
    event_type = event_type.strip()

    if event_type == "System Start":
        return "System started"
    elif event_type == "System End":
        return "System ended"
    elif event_type == "Email Check":
        # Try to extract count
        match = re.search(rf"## {time_str}.*?New Emails\*\*: (\d+)", content, re.DOTALL)
        if match:
            return f"Email check: {match.group(1)} new emails detected"
        return "Email check completed"
    elif event_type == "Task Processed":
        # Try to extract task name
        match = re.search(rf"## {time_str}.*?\*\*Task\*\*: ([^\n]+)", content, re.DOTALL)
        if match:
            task_name = match.group(1).strip()
            # Shorten if too long
            if len(task_name) > 40:
                task_name = task_name[:37] + "..."
            return f"Processed: {task_name} → Done"
        return "Task processed"
    elif event_type == "Task Moved":
        return "Task moved"
    elif event_type == "Error":
        return "Error occurred (see logs)"
    else:
        return event_type

    return event_type
