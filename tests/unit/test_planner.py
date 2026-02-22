"""Tests for Silver tier plan generator."""

import pytest
from pathlib import Path
import tempfile
import shutil
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.brain.planner import PlanGenerator, generate_plan
from src.brain.classifier import Classification


@pytest.fixture
def temp_vault():
    """Create a temporary vault with Pending_Approval directory."""
    temp_dir = tempfile.mkdtemp()
    vault_path = Path(temp_dir) / "vault"
    vault_path.mkdir()
    (vault_path / "Pending_Approval").mkdir()
    yield vault_path
    shutil.rmtree(temp_dir)


@pytest.fixture
def sample_classification():
    """Create a sample sensitive classification."""
    return Classification(
        action_type="reply",
        classification="sensitive",
        confidence=0.8,
        reasoning="Content suggests reply needed",
        requires_approval=True,
        approval_reason="Task classified as sensitive: reply action",
    )


@pytest.fixture
def sample_task_content():
    """Create sample task file content."""
    return """---
subject: Client Pricing Request
from: client@example.com
source: email
date: 2025-01-15T10:00:00
status: needs_action
---

## Content
Hi, can you send me pricing information for your enterprise plan?
We need this by end of week.
"""


def test_generate_plan_creates_file(temp_vault, sample_task_content, sample_classification):
    """Plan generation should create a file in Pending_Approval."""
    task_path = temp_vault / "Needs_Action" / "test_task.md"
    task_path.parent.mkdir(exist_ok=True)
    task_path.write_text(sample_task_content)

    plan_path = generate_plan(
        task_content=sample_task_content,
        task_path=task_path,
        classification=sample_classification,
        vault_path=temp_vault,
    )

    assert plan_path is not None
    assert plan_path.exists()
    assert plan_path.parent.name == "Pending_Approval"


def test_plan_has_required_sections(temp_vault, sample_task_content, sample_classification):
    """Generated plan should have Action Steps, Risks, and Expected Outcomes sections."""
    task_path = temp_vault / "Needs_Action" / "test_task.md"
    task_path.parent.mkdir(exist_ok=True)
    task_path.write_text(sample_task_content)

    plan_path = generate_plan(
        task_content=sample_task_content,
        task_path=task_path,
        classification=sample_classification,
        vault_path=temp_vault,
    )

    assert plan_path is not None
    content = plan_path.read_text(encoding="utf-8")

    # These are the sections required by _validate_plan_md in brain_loop
    assert "## Action Steps" in content or "## Proposed Action Steps" in content
    assert "## Risks" in content or "## Risks & Considerations" in content
    assert "## Expected Outcomes" in content


def test_plan_contains_task_metadata(temp_vault, sample_task_content, sample_classification):
    """Generated plan should contain metadata from the task."""
    task_path = temp_vault / "Needs_Action" / "test_task.md"
    task_path.parent.mkdir(exist_ok=True)
    task_path.write_text(sample_task_content)

    plan_path = generate_plan(
        task_content=sample_task_content,
        task_path=task_path,
        classification=sample_classification,
        vault_path=temp_vault,
    )

    content = plan_path.read_text(encoding="utf-8")
    assert "Client Pricing Request" in content
    assert "email" in content.lower()


def test_plan_filename_format(temp_vault, sample_task_content, sample_classification):
    """Plan filename should follow the expected pattern."""
    task_path = temp_vault / "Needs_Action" / "test_task.md"
    task_path.parent.mkdir(exist_ok=True)
    task_path.write_text(sample_task_content)

    plan_path = generate_plan(
        task_content=sample_task_content,
        task_path=task_path,
        classification=sample_classification,
        vault_path=temp_vault,
    )

    assert plan_path.name.startswith("plan_")
    assert "test_task" in plan_path.name
    assert plan_path.name.endswith(".md")


def test_generate_plan_with_missing_template_uses_fallback(temp_vault, sample_task_content, sample_classification):
    """Plan generation should work even without the template file."""
    task_path = temp_vault / "Needs_Action" / "test_task.md"
    task_path.parent.mkdir(exist_ok=True)
    task_path.write_text(sample_task_content)

    # The template won't exist at vault_path.parent / "src/vault/templates/Plan.md"
    # so PlanGenerator should use the fallback basic template
    plan_path = generate_plan(
        task_content=sample_task_content,
        task_path=task_path,
        classification=sample_classification,
        vault_path=temp_vault,
    )

    assert plan_path is not None
    content = plan_path.read_text(encoding="utf-8")
    # Fallback template should still have required sections
    assert "Action Steps" in content
    assert "Risks" in content
    assert "Expected Outcomes" in content


def test_extract_task_metadata(temp_vault):
    """Metadata extraction should parse frontmatter correctly."""
    generator = PlanGenerator(temp_vault)
    content = """---
subject: Test Subject
source: whatsapp
date: 2025-01-15
---

## Content
This is the body content of the task.
"""
    metadata = generator._extract_task_metadata(content)
    assert metadata["subject"] == "Test Subject"
    assert metadata["source"] == "whatsapp"
    assert "body content" in metadata["summary"]
