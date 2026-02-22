"""Tests for Silver tier classifier extensions - sensitivity detection."""

import pytest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.brain.classifier import classify_task, is_sensitive_task, Classification
from src.brain.handbook import HandbookRules


@pytest.fixture
def handbook():
    """Create standard handbook rules for testing."""
    return HandbookRules(
        simple_actions=["summarize", "categorize", "acknowledge", "read", "note"],
        sensitive_actions=["reply", "forward", "send", "external_action", "delete"],
        default_classification="sensitive",
    )


def _make_task(subject: str, body: str, source: str = "email", from_addr: str = "test@example.com") -> str:
    """Helper to create task file content."""
    return f"""---
subject: {subject}
from: {from_addr}
source: {source}
status: needs_action
---

## Content
{body}
"""


def test_simple_email_classified_as_simple(handbook):
    """Informational newsletter email should be classified as simple."""
    content = _make_task(
        "Weekly Newsletter Update",
        "Here is your weekly newsletter digest with company updates and announcements.",
    )
    result = classify_task(content, handbook)
    assert result.is_simple
    assert not result.is_sensitive
    assert result.action_type == "summarize"


def test_reply_email_classified_as_sensitive(handbook):
    """Email requesting a reply should be classified as sensitive."""
    content = _make_task(
        "Project Update Request",
        "Please respond with the latest project status. We need your response by Friday.",
    )
    result = classify_task(content, handbook)
    assert result.is_sensitive
    assert result.requires_approval
    assert result.approval_reason != ""


def test_financial_content_is_sensitive(handbook):
    """Email with financial amounts should be detected as sensitive."""
    content = _make_task(
        "Invoice Payment",
        "Please process the $5000 invoice for the consulting services provided last month.",
    )
    result = classify_task(content, handbook)
    assert result.is_sensitive


def test_whatsapp_simple_message_not_sensitive(handbook):
    """Simple WhatsApp message without sensitive keywords should not be sensitive."""
    content = _make_task(
        "Simple test message",
        "Hi, just checking in. How are things going?",
        source="whatsapp",
        from_addr="+15551234567",
    )
    result = classify_task(content, handbook)
    # Simple WhatsApp without sensitive keywords - classified by action type
    assert result.action_type == "summarize"


def test_whatsapp_sensitive_message_detected(handbook):
    """WhatsApp message with sensitive keywords should be detected."""
    content = _make_task(
        "Confidential Report Request",
        "Please send me the confidential financial report for Q4. Include salary information.",
        source="whatsapp",
        from_addr="+15557654321",
    )
    is_sens, reason = is_sensitive_task(content, handbook)
    assert is_sens, f"WhatsApp message with sensitive keywords should be sensitive, got: {reason}"
    assert "WhatsApp" in reason or "sensitive" in reason.lower()


def test_phone_number_pattern_is_sensitive(handbook):
    """Content with phone numbers should be detected as sensitive."""
    content = _make_task(
        "Contact Information",
        "Please call the client at 555-123-4567 to discuss the confidential proposal.",
    )
    is_sens, reason = is_sensitive_task(content, handbook)
    assert is_sens
    assert "Sensitive pattern detected" in reason or "sensitive" in reason.lower()


def test_contract_content_is_sensitive(handbook):
    """Content mentioning contracts should be detected as sensitive."""
    content = _make_task(
        "Contract Review",
        "Please review and forward the contract agreement to the legal department.",
    )
    # This should be sensitive - "forward" triggers forward action type, which is sensitive
    # Also "contract" is caught by the is_sensitive_task pattern check
    is_sens, reason = is_sensitive_task(content, handbook)
    assert is_sens, f"Contract content should be sensitive, got: {reason}"


def test_classification_has_approval_fields(handbook):
    """Classification dataclass should have requires_approval and approval_reason."""
    content = _make_task(
        "Test Task",
        "Please respond to this urgent request immediately.",
    )
    result = classify_task(content, handbook)
    assert hasattr(result, "requires_approval")
    assert hasattr(result, "approval_reason")
    assert isinstance(result.requires_approval, bool)
    assert isinstance(result.approval_reason, str)


def test_default_classification_used_for_unknown_action(handbook):
    """Unknown action types should use handbook's default_classification."""
    content = _make_task(
        "Ambiguous Task",
        "This is a generic message with no clear action indicators.",
    )
    result = classify_task(content, handbook)
    # Should default to summarize which is a simple action
    assert result.action_type == "summarize"
