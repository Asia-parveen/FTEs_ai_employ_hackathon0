"""Folder counter - counts task files in each workflow folder."""

from pathlib import Path
from dataclasses import dataclass
from datetime import datetime, date


@dataclass
class FolderCounts:
    """Task counts per workflow folder."""

    needs_action: int = 0
    in_progress: int = 0
    pending_approval: int = 0
    approved: int = 0
    done_today: int = 0
    done_total: int = 0

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return {
            "Needs Action": self.needs_action,
            "In Progress": self.in_progress,
            "Pending Approval": self.pending_approval,
            "Approved": self.approved,
            "Done (today)": self.done_today,
        }


def count_md_files(folder_path: Path) -> int:
    """Count markdown files in a folder."""
    if not folder_path.exists():
        return 0
    return len(list(folder_path.glob("*.md")))


def count_files_modified_today(folder_path: Path) -> int:
    """Count markdown files modified today."""
    if not folder_path.exists():
        return 0

    today = date.today()
    count = 0

    for file_path in folder_path.glob("*.md"):
        try:
            mtime = datetime.fromtimestamp(file_path.stat().st_mtime)
            if mtime.date() == today:
                count += 1
        except OSError:
            continue

    return count


def get_folder_counts(vault_path: str | Path) -> FolderCounts:
    """
    Get task counts for all workflow folders.

    Args:
        vault_path: Path to vault root

    Returns:
        FolderCounts with counts per folder
    """
    vault_path = Path(vault_path)

    return FolderCounts(
        needs_action=count_md_files(vault_path / "Needs_Action"),
        in_progress=count_md_files(vault_path / "In_Progress"),
        pending_approval=count_md_files(vault_path / "Pending_Approval"),
        approved=count_md_files(vault_path / "Approved"),
        done_today=count_files_modified_today(vault_path / "Done"),
        done_total=count_md_files(vault_path / "Done"),
    )
