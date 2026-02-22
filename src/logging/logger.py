"""Daily log file management for audit trail."""

from pathlib import Path
from datetime import datetime
from dataclasses import dataclass
from enum import Enum


class Severity(Enum):
    """Log entry severity levels."""

    INFO = "Info"
    WARNING = "Warning"
    ERROR = "Error"
    CRITICAL = "Critical"


@dataclass
class LogEntry:
    """A single log entry."""

    timestamp: datetime
    event_type: str
    details: dict

    def format(self) -> str:
        """Format the log entry as markdown."""
        time_str = self.timestamp.strftime("%H:%M:%S")
        lines = [f"## {time_str} — {self.event_type}", ""]

        for key, value in self.details.items():
            lines.append(f"- **{key}**: {value}")

        lines.append("")
        return "\n".join(lines)


class DailyLogger:
    """Manages daily log files in the vault's Logs folder."""

    def __init__(self, vault_path: str | Path):
        """
        Initialize the logger.

        Args:
            vault_path: Path to the vault root directory
        """
        self.vault_path = Path(vault_path)
        self.logs_dir = self.vault_path / "Logs"
        self._ensure_logs_dir()

    def _ensure_logs_dir(self):
        """Create Logs directory if it doesn't exist."""
        if not self.logs_dir.exists():
            self.logs_dir.mkdir(parents=True)

    def _get_log_path(self, date: datetime | None = None) -> Path:
        """Get the path to the log file for a given date."""
        if date is None:
            date = datetime.now()
        filename = date.strftime("%Y-%m-%d") + ".md"
        return self.logs_dir / filename

    def _create_log_file(self, log_path: Path, date: datetime):
        """Create a new log file with header."""
        date_str = date.strftime("%Y-%m-%d")
        header = f"""# Log: {date_str}

## Summary

- **Tasks Processed**: 0
- **Emails Detected**: 0
- **Errors**: 0
- **Start Time**: --
- **Last Activity**: --

---

"""
        log_path.write_text(header, encoding="utf-8")

    def _update_summary(self, log_path: Path, updates: dict):
        """Update the summary section of a log file."""
        content = log_path.read_text(encoding="utf-8")

        for key, value in updates.items():
            # Find and replace summary line
            old_pattern = f"- **{key}**: "
            if old_pattern in content:
                # Find the line and replace the value
                lines = content.split("\n")
                for i, line in enumerate(lines):
                    if line.startswith(old_pattern):
                        lines[i] = f"- **{key}**: {value}"
                        break
                content = "\n".join(lines)

        log_path.write_text(content, encoding="utf-8")

    def _increment_summary_count(self, log_path: Path, field: str, increment: int = 1):
        """
        Increment a numeric count in the summary section.

        Args:
            log_path: Path to the log file
            field: Field name to increment (e.g., "Tasks Processed")
            increment: Amount to add (default 1)
        """
        content = log_path.read_text(encoding="utf-8")
        old_pattern = f"- **{field}**: "

        if old_pattern not in content:
            return

        lines = content.split("\n")
        for i, line in enumerate(lines):
            if line.startswith(old_pattern):
                # Extract current value
                current_str = line[len(old_pattern):]
                try:
                    current = int(current_str)
                except ValueError:
                    current = 0
                lines[i] = f"- **{field}**: {current + increment}"
                break

        log_path.write_text("\n".join(lines), encoding="utf-8")

    def log(
        self,
        event_type: str,
        details: dict,
        timestamp: datetime | None = None,
    ) -> Path:
        """
        Append a log entry to today's log file.

        Args:
            event_type: Type of event (e.g., "System Start", "Task Processed")
            details: Dictionary of details to log
            timestamp: Optional timestamp (defaults to now)

        Returns:
            Path to the log file
        """
        if timestamp is None:
            timestamp = datetime.now()

        log_path = self._get_log_path(timestamp)

        # Create file if it doesn't exist
        if not log_path.exists():
            self._create_log_file(log_path, timestamp)
            # Update start time
            self._update_summary(log_path, {"Start Time": timestamp.strftime("%I:%M %p")})

        # Create and format entry
        entry = LogEntry(timestamp=timestamp, event_type=event_type, details=details)
        entry_text = entry.format()

        # Append to file
        with log_path.open("a", encoding="utf-8") as f:
            f.write(entry_text)
            f.write("---\n\n")

        # Update last activity
        self._update_summary(log_path, {"Last Activity": timestamp.strftime("%I:%M %p")})

        return log_path

    def log_system_start(self, vault_status: str) -> Path:
        """Log system start event."""
        return self.log("System Start", {"Event": "Brain loop initiated", "Vault Status": vault_status})

    def log_email_check(
        self, new_emails: int, tasks_created: int, skipped: int = 0, errors: int = 0
    ) -> Path:
        """Log email check event."""
        log_path = self.log(
            "Email Check",
            {
                "New Emails": new_emails,
                "Tasks Created": tasks_created,
                "Skipped (duplicates)": skipped,
                "Errors": errors,
            },
        )
        # Update summary counts
        if new_emails > 0:
            self._increment_summary_count(log_path, "Emails Detected", new_emails)
        if errors > 0:
            self._increment_summary_count(log_path, "Errors", errors)
        return log_path

    def log_task_processed(
        self,
        task_filename: str,
        classification: str,
        action: str,
        outcome: str,
        duration_seconds: float,
    ) -> Path:
        """Log task processed event."""
        log_path = self.log(
            "Task Processed",
            {
                "Task": task_filename,
                "Classification": classification,
                "Action": action,
                "Outcome": outcome,
                "Duration": f"{duration_seconds:.1f}s",
            },
        )
        # Update summary count
        self._increment_summary_count(log_path, "Tasks Processed")
        return log_path

    def log_task_moved(
        self, task_filename: str, from_folder: str, to_folder: str, reason: str
    ) -> Path:
        """Log task moved event."""
        return self.log(
            "Task Moved",
            {
                "Task": task_filename,
                "From": from_folder,
                "To": to_folder,
                "Reason": reason,
            },
        )

    def log_error(
        self,
        error_type: str,
        context: str,
        details: str,
        action_taken: str,
        severity: Severity = Severity.ERROR,
    ) -> Path:
        """Log error event."""
        log_path = self.log(
            "Error",
            {
                "Type": error_type,
                "Context": context,
                "Details": details,
                "Action": action_taken,
                "Severity": severity.value,
            },
        )
        # Update summary count
        self._increment_summary_count(log_path, "Errors")
        return log_path

    # --- Silver Tier: Approval Workflow Logging ---

    def log_info(self, message: str, severity: Severity = Severity.INFO) -> Path:
        """Log an informational message."""
        return self.log(
            "Info",
            {
                "Message": message,
                "Severity": severity.value,
            },
        )

    def log_approval_required(
        self,
        task_filename: str,
        sensitivity_reason: str,
        plan_generated: bool,
    ) -> Path:
        """Log when a task requires approval."""
        return self.log(
            "Approval Required",
            {
                "Task": task_filename,
                "Reason": sensitivity_reason,
                "Plan Generated": "Yes" if plan_generated else "No",
                "Status": "Moved to /Pending_Approval/",
            },
        )

    def log_approval_granted(
        self,
        task_filename: str,
        approver: str = "CEO/Manual",
        plan_reviewed: bool = True,
    ) -> Path:
        """Log when a task is approved."""
        return self.log(
            "Approval Granted",
            {
                "Task": task_filename,
                "Approved By": approver,
                "Plan Reviewed": "Yes" if plan_reviewed else "No",
                "Action": "Moved to /Approved/ for execution",
            },
        )

    def log_approval_denied(
        self,
        task_filename: str,
        reason: str,
        approver: str = "CEO/Manual",
    ) -> Path:
        """Log when a task is denied approval."""
        return self.log(
            "Approval Denied",
            {
                "Task": task_filename,
                "Denied By": approver,
                "Reason": reason,
                "Action": "Moved to /Done/ without execution",
            },
        )

    def log_mcp_execution(
        self,
        task_filename: str,
        execution_result: dict,
        retry_count: int = 0,
    ) -> Path:
        """Log MCP server execution results."""
        return self.log(
            "MCP Execution",
            {
                "Task": task_filename,
                "Success": "Yes" if execution_result.get("success") else "No",
                "Message ID": execution_result.get("message_id", "N/A"),
                "Retry Count": retry_count,
                "Error": execution_result.get("error", "None"),
            },
        )

    def log_recovery_action(
        self,
        action: str,
        affected_file: str,
        reason: str,
    ) -> Path:
        """Log recovery actions for orphaned or stuck files."""
        return self.log(
            "Recovery Action",
            {
                "Action": action,
                "Affected File": affected_file,
                "Reason": reason,
                "Status": "RECOVERY: Manual intervention required",
            },
        )

    def log_system_end(self, tasks_processed: int, errors: int, duration_seconds: float) -> Path:
        """Log system end event."""
        return self.log(
            "System End",
            {
                "Tasks Processed": tasks_processed,
                "Errors": errors,
                "Total Duration": "{duration_seconds:.1f}s",
                "Next Run": "manual or scheduled",
            },
        )

    def get_today_stats(self) -> dict:
        """
        Get statistics from today's log file.

        Returns:
            dict with 'tasks_processed', 'emails_detected', 'errors' counts
        """
        log_path = self._get_log_path()

        if not log_path.exists():
            return {"tasks_processed": 0, "emails_detected": 0, "errors": 0}

        content = log_path.read_text(encoding="utf-8")

        # Count occurrences of event types
        tasks_processed = content.count("## ") - 1  # Subtract summary header
        task_events = content.count("— Task Processed")
        error_events = content.count("— Error")

        # Try to extract from summary
        stats = {"tasks_processed": task_events, "emails_detected": 0, "errors": error_events}

        return stats

    # --- Error Logging Helpers ---

    def log_exception(
        self,
        exception: Exception,
        context: str,
        action_taken: str = "Operation failed",
        severity: Severity = Severity.ERROR,
    ) -> Path:
        """
        Log an exception with automatic type extraction.

        Args:
            exception: The exception that was caught
            context: What operation was being performed
            action_taken: How the system responded
            severity: Error severity level

        Returns:
            Path to the log file
        """
        return self.log_error(
            error_type=type(exception).__name__,
            context=context,
            details=str(exception),
            action_taken=action_taken,
            severity=severity,
        )

    def log_warning(
        self,
        warning_type: str,
        context: str,
        details: str,
        action_taken: str = "Continuing with caution",
    ) -> Path:
        """
        Log a warning (non-critical issue).

        Args:
            warning_type: Category of warning
            context: What operation was being performed
            details: Warning details
            action_taken: How the system responded

        Returns:
            Path to the log file
        """
        return self.log_error(
            error_type=warning_type,
            context=context,
            details=details,
            action_taken=action_taken,
            severity=Severity.WARNING,
        )

    def log_critical(
        self,
        error_type: str,
        context: str,
        details: str,
        action_taken: str = "System halted",
    ) -> Path:
        """
        Log a critical error (system-wide issue).

        Args:
            error_type: Category of error
            context: What operation was being performed
            details: Error details
            action_taken: How the system responded

        Returns:
            Path to the log file
        """
        return self.log_error(
            error_type=error_type,
            context=context,
            details=details,
            action_taken=action_taken,
            severity=Severity.CRITICAL,
        )
