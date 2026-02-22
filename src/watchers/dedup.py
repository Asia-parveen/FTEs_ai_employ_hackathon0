"""Deduplication tracker - prevents processing the same email twice."""

import json
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass, field


@dataclass
class DedupTracker:
    """Tracks processed email IDs to prevent duplicates."""

    processed_ids: set[str] = field(default_factory=set)
    last_check: datetime | None = None
    total_processed: int = 0

    def is_processed(self, email_id: str) -> bool:
        """Check if an email ID has already been processed."""
        return email_id in self.processed_ids

    def mark_processed(self, email_id: str):
        """Mark an email ID as processed."""
        if email_id not in self.processed_ids:
            self.processed_ids.add(email_id)
            self.total_processed += 1

    def update_last_check(self):
        """Update the last check timestamp."""
        self.last_check = datetime.now()

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "processed_ids": list(self.processed_ids),
            "last_check": self.last_check.isoformat() if self.last_check else None,
            "total_processed": self.total_processed,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "DedupTracker":
        """Create from dictionary."""
        last_check = None
        if data.get("last_check"):
            try:
                last_check = datetime.fromisoformat(data["last_check"])
            except (ValueError, TypeError):
                pass

        return cls(
            processed_ids=set(data.get("processed_ids", [])),
            last_check=last_check,
            total_processed=data.get("total_processed", 0),
        )


# Default path for dedup tracker file (project root)
DEFAULT_TRACKER_PATH = ".processed_emails.json"


def load_tracker(tracker_path: str | Path | None = None) -> DedupTracker:
    """
    Load dedup tracker from JSON file.

    Args:
        tracker_path: Path to tracker file (defaults to .processed_emails.json)

    Returns:
        DedupTracker object (empty if file doesn't exist)
    """
    if tracker_path is None:
        tracker_path = Path(DEFAULT_TRACKER_PATH)
    else:
        tracker_path = Path(tracker_path)

    if not tracker_path.exists():
        return DedupTracker()

    try:
        with open(tracker_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return DedupTracker.from_dict(data)
    except (json.JSONDecodeError, OSError) as e:
        # File corrupted, return empty tracker
        print(f"Warning: Could not load tracker file: {e}")
        return DedupTracker()


def save_tracker(
    tracker: DedupTracker,
    tracker_path: str | Path | None = None,
):
    """
    Save dedup tracker to JSON file.

    Args:
        tracker: DedupTracker object
        tracker_path: Path to tracker file (defaults to .processed_emails.json)
    """
    if tracker_path is None:
        tracker_path = Path(DEFAULT_TRACKER_PATH)
    else:
        tracker_path = Path(tracker_path)

    try:
        with open(tracker_path, "w", encoding="utf-8") as f:
            json.dump(tracker.to_dict(), f, indent=2)
    except OSError as e:
        print(f"Warning: Could not save tracker file: {e}")


def filter_new_emails(email_ids: list[str], tracker: DedupTracker) -> list[str]:
    """
    Filter out already-processed email IDs.

    Args:
        email_ids: List of email IDs to check
        tracker: DedupTracker object

    Returns:
        List of email IDs that haven't been processed
    """
    return [eid for eid in email_ids if not tracker.is_processed(eid)]
