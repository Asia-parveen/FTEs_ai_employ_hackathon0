"""Log entry formatters for different entry types per contracts/log-entry.md."""

from datetime import datetime
from dataclasses import dataclass
from enum import Enum


class EntryType(Enum):
    """Log entry types as defined in contracts/log-entry.md."""

    SYSTEM_START = "System Start"
    EMAIL_CHECK = "Email Check"
    TASK_PROCESSED = "Task Processed"
    TASK_MOVED = "Task Moved"
    ERROR = "Error"
    SYSTEM_END = "System End"


class Severity(Enum):
    """Log entry severity levels."""

    INFO = "Info"
    WARNING = "Warning"
    ERROR = "Error"
    CRITICAL = "Critical"


@dataclass
class FormattedEntry:
    """A formatted log entry ready for writing."""

    timestamp: datetime
    entry_type: EntryType
    content: str

    def to_markdown(self) -> str:
        """Convert to markdown string with timestamp header."""
        time_str = self.timestamp.strftime("%H:%M:%S")
        return f"## {time_str} — {self.entry_type.value}\n\n{self.content}\n"


def format_system_start(
    timestamp: datetime,
    vault_status: str,
) -> FormattedEntry:
    """
    Format a System Start entry.

    Args:
        timestamp: When the event occurred
        vault_status: Description of vault state (e.g., "3 tasks in Needs_Action")

    Returns:
        FormattedEntry ready for writing
    """
    content = f"""- **Event**: Brain loop initiated
- **Vault Status**: {vault_status}
"""
    return FormattedEntry(
        timestamp=timestamp,
        entry_type=EntryType.SYSTEM_START,
        content=content,
    )


def format_email_check(
    timestamp: datetime,
    new_emails: int,
    tasks_created: int,
    skipped: int = 0,
    errors: int = 0,
) -> FormattedEntry:
    """
    Format an Email Check entry.

    Args:
        timestamp: When the check occurred
        new_emails: Number of new emails found
        tasks_created: Number of task files created
        skipped: Number of duplicates skipped
        errors: Number of errors during processing

    Returns:
        FormattedEntry ready for writing
    """
    content = f"""- **New Emails**: {new_emails}
- **Tasks Created**: {tasks_created}
- **Skipped (duplicates)**: {skipped}
- **Errors**: {errors}
"""
    return FormattedEntry(
        timestamp=timestamp,
        entry_type=EntryType.EMAIL_CHECK,
        content=content,
    )


def format_task_processed(
    timestamp: datetime,
    task_filename: str,
    classification: str,
    action: str,
    outcome: str,
    duration_seconds: float,
) -> FormattedEntry:
    """
    Format a Task Processed entry.

    Args:
        timestamp: When processing completed
        task_filename: Name of the task file
        classification: "Simple (action_type)" or "Sensitive (action_type)"
        action: What action was taken
        outcome: Result description
        duration_seconds: How long processing took

    Returns:
        FormattedEntry ready for writing
    """
    content = f"""- **Task**: {task_filename}
- **Classification**: {classification}
- **Action**: {action}
- **Outcome**: {outcome}
- **Duration**: {duration_seconds:.1f}s
"""
    return FormattedEntry(
        timestamp=timestamp,
        entry_type=EntryType.TASK_PROCESSED,
        content=content,
    )


def format_task_moved(
    timestamp: datetime,
    task_filename: str,
    from_folder: str,
    to_folder: str,
    reason: str,
) -> FormattedEntry:
    """
    Format a Task Moved entry.

    Args:
        timestamp: When the move occurred
        task_filename: Name of the task file
        from_folder: Source folder
        to_folder: Destination folder
        reason: Why the move happened

    Returns:
        FormattedEntry ready for writing
    """
    content = f"""- **Task**: {task_filename}
- **From**: {from_folder}
- **To**: {to_folder}
- **Reason**: {reason}
"""
    return FormattedEntry(
        timestamp=timestamp,
        entry_type=EntryType.TASK_MOVED,
        content=content,
    )


def format_error(
    timestamp: datetime,
    error_type: str,
    context: str,
    details: str,
    action_taken: str,
    severity: Severity = Severity.ERROR,
) -> FormattedEntry:
    """
    Format an Error entry.

    Args:
        timestamp: When the error occurred
        error_type: Category of error
        context: What was happening when error occurred
        details: Error message or details
        action_taken: How the system responded
        severity: Error severity level

    Returns:
        FormattedEntry ready for writing
    """
    content = f"""- **Type**: {error_type}
- **Context**: {context}
- **Details**: {details}
- **Action**: {action_taken}
- **Severity**: {severity.value}
"""
    return FormattedEntry(
        timestamp=timestamp,
        entry_type=EntryType.ERROR,
        content=content,
    )


def format_system_end(
    timestamp: datetime,
    tasks_processed: int,
    errors: int,
    duration_seconds: float,
    next_run: str = "manual or scheduled",
) -> FormattedEntry:
    """
    Format a System End entry.

    Args:
        timestamp: When the run completed
        tasks_processed: Total tasks processed in this run
        errors: Total errors in this run
        duration_seconds: Total run duration
        next_run: When next run is expected

    Returns:
        FormattedEntry ready for writing
    """
    content = f"""- **Tasks Processed**: {tasks_processed}
- **Errors**: {errors}
- **Total Duration**: {duration_seconds:.1f}s
- **Next Run**: {next_run}
"""
    return FormattedEntry(
        timestamp=timestamp,
        entry_type=EntryType.SYSTEM_END,
        content=content,
    )
