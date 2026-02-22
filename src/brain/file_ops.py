"""File operations - move task files between folders."""

from pathlib import Path
import shutil
import re
from datetime import datetime


# Mapping of folder names to status values
FOLDER_TO_STATUS = {
    "Needs_Action": "needs_action",
    "In_Progress": "in_progress",
    "Pending_Approval": "pending_approval",
    "Approved": "approved",
    "Done": "done",
}

STATUS_TO_FOLDER = {v: k for k, v in FOLDER_TO_STATUS.items()}


def move_task(
    task_path: str | Path,
    destination_folder: str,
    vault_path: str | Path,
) -> Path:
    """
    Move a task file to a different workflow folder.

    Args:
        task_path: Current path to task file
        destination_folder: Name of destination folder (e.g., "Done")
        vault_path: Path to vault root

    Returns:
        New path to the moved file
    """
    task_path = Path(task_path)
    vault_path = Path(vault_path)

    # Validate destination folder
    if destination_folder not in FOLDER_TO_STATUS:
        raise ValueError(f"Invalid destination folder: {destination_folder}")

    # Get destination path
    dest_dir = vault_path / destination_folder
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / task_path.name

    # Read current content
    content = task_path.read_text(encoding="utf-8")

    # Update status in frontmatter
    new_status = FOLDER_TO_STATUS[destination_folder]
    content = update_status_in_frontmatter(content, new_status)

    # Write to new location
    dest_path.write_text(content, encoding="utf-8")

    # Remove from old location
    task_path.unlink()

    return dest_path


def update_status_in_frontmatter(content: str, new_status: str) -> str:
    """
    Update the status field in YAML frontmatter.

    Args:
        content: File content
        new_status: New status value

    Returns:
        Updated content
    """
    # Pattern to find status line in frontmatter
    pattern = r"^(status:\s*)(\S+)(.*)$"

    def replace_status(match):
        return f"{match.group(1)}{new_status}{match.group(3)}"

    # Only replace within frontmatter (between --- markers)
    if content.startswith("---"):
        end_marker = content.find("---", 3)
        if end_marker > 0:
            frontmatter = content[: end_marker + 3]
            body = content[end_marker + 3 :]

            frontmatter = re.sub(pattern, replace_status, frontmatter, flags=re.MULTILINE)
            return frontmatter + body

    return content


def append_processing_notes(
    task_path: str | Path,
    action: str,
    outcome: str,
    response_text: str,
) -> None:
    """
    Append processing notes to a task file.

    Args:
        task_path: Path to task file
        action: Action that was taken
        outcome: Outcome description
        response_text: Response/summary text to add
    """
    task_path = Path(task_path)
    content = task_path.read_text(encoding="utf-8")

    # Create processing notes section
    timestamp = datetime.now().isoformat()
    notes = f"""
- **Processed**: {timestamp}
- **Action**: {action}
- **Outcome**: {outcome}

{response_text}
"""

    # Find and replace the placeholder, or append to end
    if "*[To be filled by Digital FTE when processed]*" in content:
        content = content.replace(
            "*[To be filled by Digital FTE when processed]*",
            notes,
        )
    elif "## Processing Notes" in content:
        # Append after Processing Notes header
        content = content.replace(
            "## Processing Notes\n",
            f"## Processing Notes\n{notes}",
        )
    else:
        # Append to end
        content += f"\n\n## Processing Notes\n{notes}"

    task_path.write_text(content, encoding="utf-8")


def get_task_status(task_path: str | Path) -> str | None:
    """
    Get the status from a task file's frontmatter.

    Args:
        task_path: Path to task file

    Returns:
        Status string or None if not found
    """
    task_path = Path(task_path)

    if not task_path.exists():
        return None

    content = task_path.read_text(encoding="utf-8")

    match = re.search(r"^status:\s*(\S+)", content, re.MULTILINE)
    if match:
        return match.group(1).strip()

    return None


def get_task_location(task_filename: str, vault_path: str | Path) -> str | None:
    """
    Find which folder a task is currently in.

    Args:
        task_filename: Name of the task file
        vault_path: Path to vault root

    Returns:
        Folder name or None if not found
    """
    vault_path = Path(vault_path)

    for folder_name in FOLDER_TO_STATUS.keys():
        folder_path = vault_path / folder_name
        task_path = folder_path / task_filename
        if task_path.exists():
            return folder_name

    return None


def sync_frontmatter_status(task_path: str | Path) -> bool:
    """
    Sync frontmatter status to match the current folder location.

    Use this when a task was manually moved by the user and
    the frontmatter status needs to be updated to match.

    Args:
        task_path: Path to task file

    Returns:
        True if status was updated, False if already in sync or no update needed
    """
    task_path = Path(task_path)

    if not task_path.exists():
        return False

    # Get folder name from path
    folder_name = task_path.parent.name
    if folder_name not in FOLDER_TO_STATUS:
        return False  # Not in a workflow folder

    expected_status = FOLDER_TO_STATUS[folder_name]
    current_status = get_task_status(task_path)

    if current_status == expected_status:
        return False  # Already in sync

    # Update status to match folder
    content = task_path.read_text(encoding="utf-8")
    new_content = update_status_in_frontmatter(content, expected_status)
    task_path.write_text(new_content, encoding="utf-8")

    return True
