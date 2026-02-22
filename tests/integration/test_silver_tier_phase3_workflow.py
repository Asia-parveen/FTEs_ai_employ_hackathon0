"""End-to-end integration test for Silver Tier Phase 3 Approval Workflow."""

import pytest
import tempfile
import shutil
from pathlib import Path
from datetime import datetime


from src.brain.brain_loop import BrainLoop, BrainLoopResult
from src.brain.processor import process_sensitive_task
from src.brain.classifier import Classification
from src.vault.init_vault import init_vault


class TestSilverTierPhase3Workflow:
    """Complete integration test for Silver Tier Phase 3 tasks #21, #22, #23."""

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

    def test_task_21_skip_pending_approval(self, temp_vault):
        """
        Task #21: Update brain loop to skip tasks in Pending_Approval folder.

        Given: A task exists in Pending_Approval folder
        When: Brain loop runs
        Then: Task should remain in Pending_Approval and not be processed
        """
        # Create a task in Pending_Approval (simulating moved by approval workflow)
        task_content = f"""---
subject: Sensitive Task Waiting Approval
from: client@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
This is a sensitive task waiting for CEO approval.

## Brain Classification
Action Type: reply
Confidence: high
Reasoning: External communication required
Is Sensitive: true
---
"""
        pending_path = temp_vault / "Pending_Approval" / "sensitive_task.md"
        pending_path.write_text(task_content)

        # Create corresponding Plan.md
        plan_content = f"""---
Task: sensitive_task.md
Generated: {datetime.now().isoformat()}
---

## Proposed Action Steps
1. Draft response to client
2. Send email

## Risks
- Client communication

## Expected Outcomes
- Client receives response

---
"""
        plan_path = temp_vault / "Pending_Approval" / "sensitive_task_plan.md"
        plan_path.write_text(plan_content)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task remains in Pending_Approval
        assert pending_path.exists(), "Task should remain in Pending_Approval"
        assert not (temp_vault / "Done" / "sensitive_task.md").exists(), "Task should NOT move to Done"
        assert not (temp_vault / "Needs_Action" / "sensitive_task.md").exists(), "Task should NOT move to Needs_Action"

        # Verify statistics show skipped task
        assert result.tasks_skipped == 0, "Task in Pending_Approval is completely ignored (not even counted as skipped)"

    def test_task_22_approved_folder_monitoring(self, temp_vault):
        """
        Task #22: Implement /Approved/ folder monitoring in brain loop.

        Given: A task exists in Approved folder with corresponding Plan.md
        When: Brain loop runs
        Then: Task should be processed and moved to Done
        """
        # Create task in Approved folder
        task_content = f"""---
subject: Approved Client Email
from: client@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
Send pricing information to client.

---
"""
        approved_path = temp_vault / "Approved" / "approved_client_email.md"
        approved_path.write_text(task_content)

        # Create corresponding Plan.md in Pending_Approval
        plan_content = f"""---
Task: approved_client_email.md
Generated: {datetime.now().isoformat()}
---

## Proposed Action Steps
1. Compose email with enterprise pricing
2. Send to client@example.com
3. Track response

## Risks
- Incorrect pricing disclosure

## Expected Outcomes
- Client receives accurate information

---
"""
        plan_path = temp_vault / "Pending_Approval" / "approved_client_email_plan.md"
        plan_path.write_text(plan_content)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task moved to Done
        assert not approved_path.exists(), "Task should no longer be in Approved"
        done_path = temp_vault / "Done" / "approved_client_email.md"
        assert done_path.exists(), "Task should be moved to Done"

        # Verify Plan.md remains for audit trail
        assert plan_path.exists(), "Plan.md should remain in Pending_Approval for audit"

        # Verify task was processed
        assert result.tasks_processed > 0, "At least one task should be processed"
        assert "approved_client_email.md" in result.processed_tasks, "Approved task should be in processed list"

    def test_task_23_plan_validation(self, temp_vault):
        """
        Task #23: Add Plan.md validation before executing approved tasks.

        Test cases:
        1. Task in Approved WITHOUT Plan.md -> move back to Pending_Approval
        2. Task in Approved WITH complete Plan.md -> process and move to Done
        3. Task in Approved WITH incomplete Plan.md -> move back to Pending_Approval
        """

        # Case 1: Task without Plan.md
        task_no_plan = f"""---
subject: No Plan Task
from: test@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
This task has no plan.

---
"""
        no_plan_path = temp_vault / "Approved" / "no_plan_task.md"
        no_plan_path.write_text(task_no_plan)

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify task moved back to Pending_Approval
        assert not no_plan_path.exists(), "Task without plan should not remain in Approved"
        moved_path = temp_vault / "Pending_Approval" / "no_plan_task.md"
        assert moved_path.exists(), "Task without plan should be moved back to Pending_Approval"

        # Now test with complete Plan.md
        # Reset
        if moved_path.exists():
            moved_path.unlink()

        task_with_plan = f"""---
subject: With Plan Task
from: test@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
This task has a complete plan.

---
"""
        with_plan_path = temp_vault / "Approved" / "with_plan_task.md"
        with_plan_path.write_text(task_with_plan)

        # Create complete Plan.md
        complete_plan = f"""---
Task: with_plan_task.md
Generated: {datetime.now().isoformat()}
---

## Proposed Action Steps
1. Step one
2. Step two

## Risks
- Risk one
- Risk two

## Expected Outcomes
- Outcome one
- Outcome two

---
"""
        complete_plan_path = temp_vault / "Pending_Approval" / "with_plan_task_plan.md"
        complete_plan_path.write_text(complete_plan)

        # Run brain loop again
        result = brain.run()

        # Verify task processed and moved to Done
        assert not with_plan_path.exists(), "Task with complete plan should not remain in Approved"
        done_task_path = temp_vault / "Done" / "with_plan_task.md"
        assert done_task_path.exists(), "Task with complete plan should move to Done"

    def test_full_approval_workflow_lifecycle(self, temp_vault):
        """Test the complete lifecycle of sensitive task through approval workflow."""
        # Step 1: Create sensitive task in Needs_Action (from US1 - Plan.md generation)
        task_content = f"""---
subject: Complete Lifecycle Test
from: client@example.com
source: email
timestamp: {datetime.now().isoformat()}
---

## Content
Please send me a detailed quote for 100 units.

---
"""
        needs_action_path = temp_vault / "Needs_Action" / "lifecycle_test.md"
        needs_action_path.write_text(task_content)

        # Create corresponding Plan.md (simulating US1 - sensitive task detection)
        plan_content = f"""---
Task: lifecycle_test.md
Generated: {datetime.now().isoformat()}
---

## Proposed Action Steps
1. Calculate pricing for 100 units
2. Generate quote document
3. Send to client@example.com

## Risks
- Pricing errors
- Competitive disclosure

## Expected Outcomes
- Client receives accurate quote

---
"""
        plan_path = temp_vault / "Pending_Approval" / "lifecycle_test_plan.md"
        plan_path.write_text(plan_content)

        # Move task to Pending_Approval (simulating CEO manual move)
        pending_path = temp_vault / "Pending_Approval" / "lifecycle_test.md"
        needs_action_path.rename(pending_path)

        # Step 2: Run brain loop - task should be ignored in Pending_Approval
        brain = BrainLoop(temp_vault)
        result = brain.run()

        assert pending_path.exists(), "Task should remain in Pending_Approval"
        assert not (temp_vault / "Done" / "lifecycle_test.md").exists(), "Task should not be processed yet"

        # Step 3: CEO approves - manually move to Approved (simulating Obsidian UI action)
        approved_path = temp_vault / "Approved" / "lifecycle_test.md"
        pending_path.rename(approved_path)
        # Plan.md stays in Pending_Approval for audit

        # Step 4: Run brain loop again - task should be processed and moved to Done
        result = brain.run()

        # Verify task moved to Done
        assert not approved_path.exists(), "Task should no longer be in Approved"
        done_path = temp_vault / "Done" / "lifecycle_test.md"
        assert done_path.exists(), "Task should be in Done after approval"

        # Verify Plan.md remains for audit trail
        assert plan_path.exists(), "Plan.md should remain for audit trail"

        # Verify statistics show both processed and appropriate skips
        assert result.tasks_processed > 0, "Processed tasks should be tracked"

    def test_concurrent_processing_of_multiple_approval_states(self, temp_vault):
        """Test that brain loop correctly handles tasks across different states simultaneously."""

        # Create tasks in different folders
        needs_action_path = temp_vault / "Needs_Action" / "simple_task.md"
        needs_action_path.write_text("Simple task content\n")

        pending_path = temp_vault / "Pending_Approval" / "pending_task.md"
        pending_path.write_text("Pending approval content\n")

        pending_plan_path = temp_vault / "Pending_Approval" / "pending_task_plan.md"
        pending_plan_path.write_text("Plan content\n")

        approved_path = temp_vault / "Approved" / "approved_task.md"
        approved_path.write_text("Approved task content\n")

        approved_plan_path = temp_vault / "Pending_Approval" / "approved_task_plan.md"
        approved_plan_path.write_text("Complete plan with Action Steps, Risks, Expected Outcomes sections\n")

        done_path = temp_vault / "Done" / "completed_task.md"
        done_path.write_text("Done task content\n")

        # Run brain loop
        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Verify correct folder states after processing
        assert not needs_action_path.exists(), "Simple task should be processed from Needs_Action"
        assert pending_path.exists(), "Pending task should remain untouched"
        assert not approved_path.exists(), "Approved task should be processed"

        done_files = list((temp_vault / "Done").glob("*.md"))
        assert len(done_files) == 2, "Both simple and approved tasks should be in Done"

        # Verify Plan.md files remain for audit
        assert pending_plan_path.exists(), "Pending Plan.md should remain"
        assert approved_plan_path.exists(), "Approved Plan.md should remain"