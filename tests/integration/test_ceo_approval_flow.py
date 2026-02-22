"""Integration test for CEO approval workflow (User Story 2)."""

import pytest
import tempfile
import shutil
from pathlib import Path
from datetime import datetime

from src.brain.brain_loop import BrainLoop, BrainLoopResult
from src.vault.init_vault import init_vault


class TestCEOApprovalFlow:
    """Test User Story 2: CEO Reviews and Approves Sensitive Task."""

    @pytest.fixture
    def temp_vault(self):
        """Create a temporary vault directory."""
        temp_dir = tempfile.mkdtemp()
        vault_path = Path(temp_dir) / "vault"
        vault_path.mkdir()

        # Initialize vault structure
        init_vault(vault_path)

        yield vault_path

        # Cleanup
        shutil.rmtree(temp_dir)

    def test_simple_task_skips_pending_approval(self, temp_vault):
        """Test that simple tasks in Pending_Approval are NOT processed."""
        # Create a simple task
        task_content = f"""---
subject: Test Simple Task
from: test@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
This is a simple informational email that should be auto-processed.

## Brain Classification
Action Type: summarize
Confidence: high
Reasoning: Simple informational email
Is Sensitive: false
---
"""
        task_path = temp_vault / "Pending_Approval" / "test_simple.md"
        task_path.write_text(task_content)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task remains in Pending_Approval
        assert task_path.exists(), "Simple task should remain in Pending_Approval"
        assert "test_simple.md" in [t.name for t in temp_vault.glob("Pending_Approval/*.md")]

        # Verify it was NOT processed (no move to Done)
        assert not (temp_vault / "Done" / "test_simple.md").exists()

    def test_task_in_needs_action_with_plan_moves_to_done(self, temp_vault):
        """Test that tasks manually approved with Plan.md move to Done."""
        # Create a sensitive task with corresponding Plan.md
        task_content = f"""---
subject: Client Pricing Request
from: client@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
Hi, can you send me pricing information for your enterprise plan?

## Brain Classification
Action Type: reply
Confidence: high
Reasoning: Direct request requiring external response
Is Sensitive: true
---
"""
        task_path = temp_vault / "Approved" / "pricing_request.md"
        task_path.write_text(task_content)

        # Create corresponding Plan.md
        plan_content = f"""---
Task: pricing_request.md
Generated: {datetime.now().isoformat()}
---

## Proposed Action Steps
1. Compose email response with enterprise pricing details
2. Send email to client@example.com
3. Follow up in 3 days if no response

## Risks
- Sharing incorrect pricing information
- Client may request further discounts

## Expected Outcomes
- Client receives accurate pricing
- Potential $5000+ opportunity

---
"""
        plan_path = temp_vault / "Pending_Approval" / "pricing_request_plan.md"
        plan_path.write_text(plan_content)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task moved to Done
        assert not task_path.exists(), "Task should no longer be in Approved"
        assert (temp_vault / "Done" / "pricing_request.md").exists(), "Task should be in Done"

        # Verify Plan.md still exists in Pending_Approval
        assert plan_path.exists(), "Plan.md should remain in Pending_Approval"

    def test_approved_task_without_plan_moves_back_to_pending(self, temp_vault):
        """Test that approved tasks without Plan.md are moved back to Pending_Approval."""
        # Create task WITHOUT corresponding Plan.md
        task_content = f"""---
subject: Missing Plan Test
from: test@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
This task has no Plan.md

---
"""
        task_path = temp_vault / "Approved" / "missing_plan.md"
        task_path.write_text(task_content)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task moved back to Pending_Approval
        assert not task_path.exists(), "Task should not remain in Approved"
        new_path = temp_vault / "Pending_Approval" / "missing_plan.md"
        assert new_path.exists(), "Task should be moved back to Pending_Approval"

    def test_approved_task_with_incomplete_plan_moves_back(self, temp_vault):
        """Test that approved tasks with incomplete Plan.md are moved back."""
        # Create task
        task_content = f"""---
subject: Incomplete Plan Test
from: test@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
This task has incomplete Plan.md

---
"""
        task_path = temp_vault / "Approved" / "incomplete_plan.md"
        task_path.write_text(task_content)

        # Create incomplete Plan.md (missing required sections)
        plan_content = f"""---
Task: incomplete_plan.md
Generated: {datetime.now().isoformat()}
---

## Proposed Action Steps
1. Do something important

## Risks
- Some risk here

---
"""
        plan_path = temp_vault / "Pending_Approval" / "incomplete_plan_plan.md"
        plan_path.write_text(plan_content)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task moved back to Pending_Approval
        assert not task_path.exists(), "Task should not remain in Approved"
        new_path = temp_vault / "Pending_Approval" / "incomplete_plan.md"
        assert new_path.exists(), "Task should be moved back to Pending_Approval"
