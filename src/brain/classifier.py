"""Task classifier - analyzes tasks and determines action type."""

from pathlib import Path
from dataclasses import dataclass
from enum import Enum
import re

from .handbook import HandbookRules, load_handbook


class ActionType(Enum):
    """Types of actions that can be taken on a task."""

    SUMMARIZE = "summarize"
    CATEGORIZE = "categorize"
    ACKNOWLEDGE = "acknowledge"
    READ = "read"
    NOTE = "note"
    REPLY = "reply"
    FORWARD = "forward"
    DELETE = "delete"
    SEND = "send"
    EXTERNAL_ACTION = "external_action"
    UNKNOWN = "unknown"


@dataclass
class Classification:
    """Result of classifying a task."""

    action_type: str
    classification: str  # "simple" or "sensitive"
    confidence: float  # 0.0 to 1.0
    reasoning: str
    used_default: bool = False  # True if default_classification was applied
    # Silver Tier extensions
    requires_approval: bool = False
    approval_reason: str = ""

    @property
    def is_simple(self) -> bool:
        """Check if task is classified as simple (auto-execute)."""
        return self.classification == "simple"

    @property
    def is_sensitive(self) -> bool:
        """Check if task requires approval."""
        return self.classification == "sensitive" or self.requires_approval


def classify_task(
    task_content: str,
    handbook_rules: HandbookRules,
) -> Classification:
    """
    Classify a task to determine what action is needed.

    Args:
        task_content: Full content of the task file
        handbook_rules: Parsed handbook rules

    Returns:
        Classification result
    """
    # Extract key information from task
    subject = _extract_subject(task_content)
    body = _extract_body(task_content)
    full_text = f"{subject} {body}".lower()

    # Detect action type based on content
    action_type, confidence, reasoning = _detect_action_type(full_text)

    # Classify using handbook rules
    classification = handbook_rules.classify_action(action_type)

    # Check if this action type was explicitly listed or used default fallback
    action_lower = action_type.lower().strip()
    used_default = (
        action_lower not in handbook_rules.simple_actions
        and action_lower not in handbook_rules.sensitive_actions
    )

    # Append fallback info to reasoning if default was used
    if used_default:
        reasoning = (
            f"{reasoning}. Action '{action_type}' not in handbook lists, "
            f"using default_classification='{handbook_rules.default_classification}'"
        )

    # Silver Tier: Check if task requires approval
    # Always run sensitivity check - even tasks with simple handbook classification
    # may contain sensitive content (WhatsApp messages, financial data, etc.)
    requires_approval = False
    approval_reason = ""
    is_sensitive, reason = is_sensitive_task(task_content, handbook_rules)
    if is_sensitive:
        requires_approval = True
        approval_reason = reason
        classification = "sensitive"  # Override to sensitive

    return Classification(
        action_type=action_type,
        classification=classification,
        confidence=confidence,
        reasoning=reasoning,
        used_default=used_default,
        requires_approval=requires_approval,
        approval_reason=approval_reason,
    )


def is_sensitive_task(task_content: str, handbook_rules: HandbookRules) -> tuple[bool, str]:
    """
    Determine if a task is sensitive and requires approval.

    Silver Tier: This method extends the classifier to identify sensitive tasks
    that need human-in-the-loop approval. Uses standalone checks (no recursion
    back into classify_task).

    Args:
        task_content: Full content of the task file
        handbook_rules: Parsed handbook rules

    Returns:
        Tuple of (is_sensitive: bool, reason: str)
    """
    # Detect action type directly (no recursion into classify_task)
    subject = _extract_subject(task_content)
    body = _extract_body(task_content)
    full_text = f"{subject} {body}".lower()
    action_type, _, reasoning = _detect_action_type(full_text)

    # Check if handbook classifies this action as sensitive
    handbook_classification = handbook_rules.classify_action(action_type)
    if handbook_classification == "sensitive":
        return True, f"Handbook classifies '{action_type}' as sensitive: {reasoning}"

    # Additional Silver tier sensitivity checks on body content
    body_lower = body.lower()

    # Check for WhatsApp messages with sensitive content
    if "source: whatsapp" in task_content.lower():
        whatsapp_sensitive_keywords = [
            "confidential", "financial", "salary", "report",
            "send me", "forward", "transfer", "payment",
        ]
        if any(kw in body_lower for kw in whatsapp_sensitive_keywords):
            return True, "WhatsApp message contains sensitive keywords"
        return False, "WhatsApp test message - simple task"

    # Check for high-confidence sensitive content not caught by handbook rules
    sensitive_patterns = [
        (r"\$\d{4,}", "High-value financial amount"),
        (r"confidential", "Confidential document mentioned"),
        (r"\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}", "Phone number detected"),
        (r"\b[A-Z]{2}\d{6,}\b", "Possible ID number/registration"),
        (r"contract", "Legal/contractual content"),
        (r"agreement", "Legal agreement content"),
        (r"nda", "Non-disclosure agreement"),
        (r"non-disclosure", "Sensitive legal agreement"),
    ]

    for pattern, reason in sensitive_patterns:
        if re.search(pattern, body_lower, re.IGNORECASE):
            return True, f"Sensitive pattern detected: {reason}"

    # Default: not sensitive
    return False, "Task does not require approval"


def _extract_subject(content: str) -> str:
    """Extract subject from task file."""
    # Try frontmatter
    match = re.search(r"^subject:\s*(.+)$", content, re.MULTILINE)
    if match:
        return match.group(1).strip()

    # Try heading
    match = re.search(r"^#\s*Email:\s*(.+)$", content, re.MULTILINE)
    if match:
        return match.group(1).strip()

    return ""


def _extract_body(content: str) -> str:
    """Extract body content from task file."""
    # Find content section
    match = re.search(r"## Content\s*\n(.+?)(?=\n---|\n## |$)", content, re.DOTALL)
    if match:
        return match.group(1).strip()

    return content


def _detect_action_type(text: str) -> tuple[str, float, str]:
    """
    Detect what action type is needed based on content.

    Returns:
        (action_type, confidence, reasoning)
    """
    text = text.lower()

    # Check for reply indicators (sensitive)
    reply_patterns = [
        r"please respond",
        r"please reply",
        r"can you send",
        r"could you send",
        r"let me know",
        r"get back to me",
        r"waiting for your",
        r"need your response",
        r"reply needed",
        r"action required",
        r"urgent.*response",
    ]
    for pattern in reply_patterns:
        if re.search(pattern, text):
            return ("reply", 0.8, f"Content suggests reply needed: '{pattern}'")

    # Check for forward indicators (sensitive)
    forward_patterns = [
        r"forward this",
        r"please share",
        r"send this to",
        r"pass this along",
    ]
    for pattern in forward_patterns:
        if re.search(pattern, text):
            return ("forward", 0.7, f"Content suggests forwarding: '{pattern}'")

    # Check for payment/financial (sensitive)
    payment_patterns = [
        r"invoice",
        r"payment",
        r"\$\d+",
        r"transfer",
        r"bank",
        r"credit card",
        r"billing",
    ]
    for pattern in payment_patterns:
        if re.search(pattern, text):
            return ("external_action", 0.9, f"Financial content detected: '{pattern}'")

    # Check for scheduling (sensitive)
    schedule_patterns = [
        r"schedule",
        r"meeting",
        r"calendar",
        r"appointment",
        r"book a time",
    ]
    for pattern in schedule_patterns:
        if re.search(pattern, text):
            return ("external_action", 0.6, f"Scheduling content detected: '{pattern}'")

    # Default: informational email - can be summarized (simple)
    # Check if it's a newsletter, notification, or FYI
    info_patterns = [
        r"newsletter",
        r"update",
        r"notification",
        r"fyi",
        r"for your information",
        r"announcement",
        r"digest",
        r"weekly",
        r"monthly",
        r"report",
    ]
    for pattern in info_patterns:
        if re.search(pattern, text):
            return ("summarize", 0.8, f"Informational content: '{pattern}'")

    # Default to summarize for unrecognized content
    return ("summarize", 0.5, "No specific action detected, defaulting to summarize")


def classify_task_file(
    task_path: str | Path,
    vault_path: str | Path,
) -> Classification:
    """
    Classify a task file using handbook from vault.

    Args:
        task_path: Path to task file
        vault_path: Path to vault root

    Returns:
        Classification result
    """
    task_path = Path(task_path)
    vault_path = Path(vault_path)

    # Load task content
    content = task_path.read_text(encoding="utf-8")

    # Load handbook
    handbook = load_handbook(vault_path)

    return classify_task(content, handbook)
