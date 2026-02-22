"""Task file scanner - scans all workflow folders and tracks task locations."""

from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Optional


# Workflow folder names in order
WORKFLOW_FOLDERS = [
    "Needs_Action",
    "In_Progress",
    "Pending_Approval",
    "Approved",
    "Done",
]


@dataclass
class TaskLocation:
    """Location information for a task file."""

    task_id: str  # Filename without extension
    filename: str  # Full filename
    folder: str  # Current folder name
    full_path: Path  # Full path to the file

    @property
    def is_actionable(self) -> bool:
        """Check if task is in an actionable state (Needs_Action)."""
        return self.folder == "Needs_Action"

    @property
    def is_completed(self) -> bool:
        """Check if task is in Done folder."""
        return self.folder == "Done"


@dataclass
class ScanResult:
    """Result of scanning all workflow folders."""

    tasks: Dict[str, TaskLocation]  # task_id -> TaskLocation
    by_folder: Dict[str, List[str]]  # folder -> list of task_ids
    total_count: int

    def get_task(self, task_id: str) -> Optional[TaskLocation]:
        """Get location info for a task by ID."""
        return self.tasks.get(task_id)

    def get_tasks_in_folder(self, folder: str) -> List[TaskLocation]:
        """Get all tasks in a specific folder."""
        task_ids = self.by_folder.get(folder, [])
        return [self.tasks[tid] for tid in task_ids]

    def is_in_folder(self, task_id: str, folder: str) -> bool:
        """Check if a task is in a specific folder."""
        task = self.tasks.get(task_id)
        return task is not None and task.folder == folder


class TaskScanner:
    """Scans workflow folders to track task file locations."""

    def __init__(self, vault_path: str | Path):
        """
        Initialize the scanner.

        Args:
            vault_path: Path to vault root
        """
        self.vault_path = Path(vault_path)

    def scan(self) -> ScanResult:
        """
        Scan all workflow folders and build task location map.

        Returns:
            ScanResult with task locations
        """
        tasks: Dict[str, TaskLocation] = {}
        by_folder: Dict[str, List[str]] = {folder: [] for folder in WORKFLOW_FOLDERS}

        for folder_name in WORKFLOW_FOLDERS:
            folder_path = self.vault_path / folder_name
            if not folder_path.exists():
                continue

            for file_path in folder_path.glob("*.md"):
                task_id = file_path.stem  # Filename without extension
                filename = file_path.name

                location = TaskLocation(
                    task_id=task_id,
                    filename=filename,
                    folder=folder_name,
                    full_path=file_path,
                )

                tasks[task_id] = location
                by_folder[folder_name].append(task_id)

        return ScanResult(
            tasks=tasks,
            by_folder=by_folder,
            total_count=len(tasks),
        )

    def find_task(self, task_id: str) -> Optional[TaskLocation]:
        """
        Find a specific task across all folders.

        Args:
            task_id: Task ID (filename without extension)

        Returns:
            TaskLocation if found, None otherwise
        """
        for folder_name in WORKFLOW_FOLDERS:
            folder_path = self.vault_path / folder_name
            task_path = folder_path / f"{task_id}.md"
            if task_path.exists():
                return TaskLocation(
                    task_id=task_id,
                    filename=f"{task_id}.md",
                    folder=folder_name,
                    full_path=task_path,
                )
        return None


def scan_vault(vault_path: str | Path) -> ScanResult:
    """
    Convenience function to scan vault workflow folders.

    Args:
        vault_path: Path to vault root

    Returns:
        ScanResult with task locations
    """
    scanner = TaskScanner(vault_path)
    return scanner.scan()
