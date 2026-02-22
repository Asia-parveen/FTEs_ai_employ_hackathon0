"""Task processor - processes simple tasks and generates responses."""

from pathlib import Path
from dataclasses import dataclass
from datetime import datetime
import re
import shutil

from .classifier import Classification
from .planner import generate_plan


@dataclass
class ProcessingResult:
    """Result of processing a task."""

    success: bool
    action_taken: str
    outcome: str
    response_text: str
    error: str | None = None


def process_simple_task(
    task_content: str,
    classification: Classification,
) -> ProcessingResult:
    """
    Process a simple task and generate response.

    Args:
        task_content: Full content of the task file
        classification: Classification result

    Returns:
        ProcessingResult with response
    """
    action_type = classification.action_type

    try:
        if action_type == "summarize":
            return _process_summarize(task_content)
        elif action_type == "categorize":
            return _process_categorize(task_content)
        elif action_type == "acknowledge":
            return _process_acknowledge(task_content)
        elif action_type == "read":
            return _process_read(task_content)
        elif action_type == "note":
            return _process_note(task_content)
        else:
            # Unknown simple action - default to summarize
            return _process_summarize(task_content)

    except Exception as e:
        return ProcessingResult(
            success=False,
            action_taken=action_type,
            outcome="Error during processing",
            response_text="",
            error=str(e),
        )


def _process_summarize(content: str) -> ProcessingResult:
    """Generate a summary of the task content."""
    # Extract key info
    subject = _extract_field(content, "subject") or "Unknown"
    from_addr = _extract_field(content, "from") or "Unknown"
    body = _extract_body(content)

    # Generate summary
    summary_points = []

    # Identify sender type
    if "@" in from_addr:
        domain = from_addr.split("@")[-1].lower()
        if any(kw in domain for kw in ["newsletter", "noreply", "notification"]):
            summary_points.append("Automated/newsletter email")
        elif any(kw in domain for kw in ["gmail", "yahoo", "outlook", "hotmail"]):
            summary_points.append("Personal email")
        else:
            summary_points.append(f"Email from {domain}")

    # Identify content type
    body_lower = body.lower()
    if "meeting" in body_lower or "calendar" in body_lower:
        summary_points.append("Contains meeting/calendar reference")
    if "deadline" in body_lower or "due" in body_lower:
        summary_points.append("Contains deadline reference")
    if "question" in body_lower or "?" in body:
        summary_points.append("Contains question(s)")
    if len(body) < 200:
        summary_points.append("Short message")
    elif len(body) > 2000:
        summary_points.append("Long/detailed message")

    # Create summary text
    summary = f"**Summary**: {subject}\n\n"
    if summary_points:
        summary += "Key points:\n"
        for point in summary_points:
            summary += f"- {point}\n"
    summary += f"\n**Status**: Informational - no action required in Bronze MVP."

    return ProcessingResult(
        success=True,
        action_taken="summarize",
        outcome="Generated summary of email content",
        response_text=summary,
    )


def _process_categorize(content: str) -> ProcessingResult:
    """Categorize the task content."""
    body = _extract_body(content).lower()

    categories = []

    # Detect categories
    if any(kw in body for kw in ["urgent", "asap", "immediately", "critical"]):
        categories.append("URGENT")
    if any(kw in body for kw in ["meeting", "calendar", "schedule", "appointment"]):
        categories.append("Meeting")
    if any(kw in body for kw in ["invoice", "payment", "bill", "receipt"]):
        categories.append("Financial")
    if any(kw in body for kw in ["project", "task", "deadline", "milestone"]):
        categories.append("Project")
    if any(kw in body for kw in ["question", "help", "support", "issue"]):
        categories.append("Support")
    if any(kw in body for kw in ["newsletter", "update", "announcement"]):
        categories.append("Newsletter")

    if not categories:
        categories.append("General")

    category_text = ", ".join(categories)

    return ProcessingResult(
        success=True,
        action_taken="categorize",
        outcome=f"Categorized as: {category_text}",
        response_text=f"**Categories**: {category_text}",
    )


def _process_acknowledge(content: str) -> ProcessingResult:
    """Acknowledge receipt of the task."""
    return ProcessingResult(
        success=True,
        action_taken="acknowledge",
        outcome="Acknowledged receipt",
        response_text="**Status**: Message received and logged.",
    )


def _process_read(content: str) -> ProcessingResult:
    """Mark as read/reviewed."""
    return ProcessingResult(
        success=True,
        action_taken="read",
        outcome="Marked as read",
        response_text="**Status**: Content reviewed, no action needed.",
    )


def _process_note(content: str) -> ProcessingResult:
    """Add a note to the task."""
    return ProcessingResult(
        success=True,
        action_taken="note",
        outcome="Added processing note",
        response_text="**Note**: Processed by Digital FTE.",
    )


def _extract_field(content: str, field: str) -> str | None:
    """Extract a field from frontmatter."""
    pattern = rf"^{field}:\s*(.+)$"
    match = re.search(pattern, content, re.MULTILINE | re.IGNORECASE)
    if match:
        return match.group(1).strip()
    return None


def _extract_body(content: str) -> str:
    """Extract body content from task file."""
    match = re.search(r"## Content\s*\n(.+?)(?=\n---|\n## |$)", content, re.DOTALL)
    if match:
        return match.group(1).strip()
    return ""


# --- Silver Tier: Approval Workflow Processing ---


def process_sensitive_task(
    task_content: str,
    classification: Classification,
    task_path: Path,
    vault_path: Path,
    logger,
) -> ProcessingResult:
    """
    Process a sensitive task requiring approval.

    Silver Tier: This function handles sensitive tasks by generating Plan.md
    and moving task to /Pending_Approval/ for CEO review.

    Args:
        task_content: Full content of the task file
        classification: Classification result
        task_path: Path to the task file
        vault_path: Path to vault root
        logger: Logger instance for audit trail

    Returns:
        ProcessingResult with approval workflow details
    """
    try:
        # Generate Plan.md document for approval
        plan_path = generate_plan(
            task_content=task_content,
            task_path=task_path,
            classification=classification,
            vault_path=vault_path,
        )

        if not plan_path:
            return ProcessingResult(
                success=False,
                action_taken="approval_workflow",
                outcome="Failed to generate Plan.md",
                response_text="**Error**: Could not generate approval plan",
                error="Plan generation failed",
            )

        # Move task to Pending_Approval folder (using file_ops to update frontmatter status)
        from .file_ops import move_task
        pending_dir = vault_path / "Pending_Approval"
        pending_dir.mkdir(parents=True, exist_ok=True)
        move_task(task_path, "Pending_Approval", vault_path)

        # Log the approval requirement
        logger.log_approval_required(
            task_filename=task_path.name,
            sensitivity_reason=classification.approval_reason or classification.reasoning,
            plan_generated=True,
        )

        return ProcessingResult(
            success=True,
            action_taken="approval_workflow",
            outcome=f"Task requires approval - moved to /Pending_Approval/",
            response_text=f"**Approval Required**: Task moved to /Pending_Approval/\n"
                         f"**Plan Generated**: {plan_path.name}\n"
                         f"**Reason**: {classification.approval_reason}\n"
                         f"**Next Step**: CEO reviews Plan.md and moves to /Approved/",
        )

    except Exception as e:
        return ProcessingResult(
            success=False,
            action_taken="approval_workflow",
            outcome="Error in approval workflow",
            response_text="**Error**: Approval workflow failed",
            error=str(e),
        )


def move_task_to_folder(
    task_path: Path,
    target_folder: str,
    vault_path: Path,
    reason: str,
    logger=None,
) -> bool:
    """
    Move a task file to a different folder with logging.

    Silver Tier: Enhanced file movement with logging for approval workflow.

    Args:
        task_path: Path to the task file
        target_folder: Target folder name (e.g., "Approved", "Pending_Approval")
        vault_path: Path to vault root
        reason: Reason for the move
        logger: Optional logger instance

    Returns:
        True if move successful, False otherwise
    """
    try:
        target_dir = vault_path / target_folder
        target_dir.mkdir(parents=True, exist_ok=True)

        target_path = target_dir / task_path.name

        # Handle duplicate filenames
        if target_path.exists():
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            new_name = f"{timestamp}_{task_path.name}"
            target_path = target_dir / new_name

        # Move the file
        shutil.move(str(task_path), str(target_path))

        # Log if logger provided
        if logger:
            logger.log_task_moved(
                task_filename=task_path.name,
                from_folder=task_path.parent.name,
                to_folder=target_folder,
                reason=reason,
            )

        return True

    except Exception as e:
        if logger:
            logger.log_error(
                error_type="FileMoveError",
                context=f"Moving {task_path.name} to {target_folder}",
                details=str(e),
                action_taken="File remains in original location",
            )
        return False
