"""Base watcher types shared across all watcher implementations."""

from dataclasses import dataclass, field


@dataclass
class WatcherResult:
    """Result of a watcher run.

    Generic result type used by non-email watchers (e.g., WhatsApp dummy).
    The email watcher has its own WatcherResult in email_watcher.py for
    backwards compatibility with Bronze tier.
    """

    source: str
    messages_found: int = 0
    tasks_created: int = 0
    skipped_duplicates: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def success(self) -> bool:
        """Check if run was successful (no fatal errors)."""
        return len(self.errors) == 0 or self.tasks_created > 0
