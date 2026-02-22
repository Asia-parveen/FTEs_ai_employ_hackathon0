"""Task file creator - converts emails to markdown task files."""

import re
from pathlib import Path
from datetime import datetime
from dataclasses import dataclass

from .email_fetcher import EmailMessage


@dataclass
class TaskFile:
    """Represents a task file to be created."""

    filename: str
    content: str
    source: str
    source_id: str


def create_task_from_email(email_msg: EmailMessage, vault_path: str | Path) -> TaskFile:
    """
    Create a task file from an email message.

    Args:
        email_msg: EmailMessage object
        vault_path: Path to vault root

    Returns:
        TaskFile object ready to be written
    """
    vault_path = Path(vault_path)

    # Generate filename
    filename = generate_task_filename(
        source="email",
        date=email_msg.date,
        subject=email_msg.subject,
        vault_path=vault_path,
    )

    # Generate content
    content = format_task_content(email_msg)

    return TaskFile(
        filename=filename,
        content=content,
        source="email",
        source_id=email_msg.id,
    )


def generate_task_filename(
    source: str,
    date: datetime,
    subject: str,
    vault_path: Path,
) -> str:
    """
    Generate a unique task filename.

    Format: {source}_{date}_{subject-slug}.md

    Args:
        source: Source type (email, whatsapp)
        date: Message date
        subject: Message subject
        vault_path: Path to vault root (for duplicate checking)

    Returns:
        Unique filename string
    """
    date_str = date.strftime("%Y-%m-%d")
    slug = create_slug(subject)

    base_filename = f"{source}_{date_str}_{slug}.md"

    # Check for duplicates in Needs_Action folder
    needs_action = vault_path / "Needs_Action"
    if needs_action.exists():
        existing = list(needs_action.glob(f"{source}_{date_str}_{slug}*.md"))
        if existing:
            # Add counter suffix
            counter = len(existing)
            base_filename = f"{source}_{date_str}_{slug}_{counter:02d}.md"

    return base_filename


def create_slug(text: str, max_length: int = 50) -> str:
    """
    Create a URL-safe slug from text.

    Args:
        text: Input text
        max_length: Maximum slug length

    Returns:
        Lowercase slug with hyphens
    """
    if not text:
        return "untitled"

    # Convert to lowercase
    slug = text.lower()

    # Remove special characters
    slug = re.sub(r"[!@#$%^&*()[\]{}|\\/:;\"'<>,.?]", "", slug)

    # Replace spaces and underscores with hyphens
    slug = re.sub(r"[\s_]+", "-", slug)

    # Remove multiple consecutive hyphens
    slug = re.sub(r"-+", "-", slug)

    # Remove leading/trailing hyphens
    slug = slug.strip("-")

    # Truncate to max length
    if len(slug) > max_length:
        slug = slug[:max_length].rstrip("-")

    return slug or "untitled"


def format_task_content(email_msg: EmailMessage) -> str:
    """
    Format email as markdown task file content.

    Args:
        email_msg: EmailMessage object

    Returns:
        Markdown content string
    """
    now = datetime.now()

    # Format frontmatter
    frontmatter = f"""---
source: email
source_id: {email_msg.id}
from: {email_msg.from_address}
subject: {email_msg.subject}
received: {email_msg.date.isoformat()}
created: {now.isoformat()}
status: needs_action
---"""

    # Format body
    date_display = email_msg.date.strftime("%Y-%m-%d %I:%M %p")

    body = f"""# Email: {email_msg.subject}

**From**: {email_msg.from_address}
**Date**: {date_display}

## Content

{email_msg.body}

---

## Processing Notes

*[To be filled by Digital FTE when processed]*
"""

    return frontmatter + "\n\n" + body


def write_task_file(task: TaskFile, vault_path: str | Path) -> Path:
    """
    Write a task file to the Needs_Action folder.

    Args:
        task: TaskFile object
        vault_path: Path to vault root

    Returns:
        Path to the created file
    """
    vault_path = Path(vault_path)
    needs_action = vault_path / "Needs_Action"

    # Ensure folder exists
    needs_action.mkdir(parents=True, exist_ok=True)

    # Write file
    file_path = needs_action / task.filename
    file_path.write_text(task.content, encoding="utf-8")

    return file_path
