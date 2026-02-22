"""Integration test for sensitive task detection and approval routing (User Story 1)."""

import pytest
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.brain.brain_loop import BrainLoop, BrainLoopResult
from src.vault.init_vault import init_vault


class TestSensitiveTaskFlow:
    """Test User Story 1: Sensitive task detection, Plan.md generation, move to Pending_Approval."""

    @pytest.fixture
    def temp_vault(self):
        """Create a temporary vault directory."""
        temp_dir = tempfile.mkdtemp()
        vault_path = Path(temp_dir) / "vault"
        vault_path.mkdir()
        init_vault(vault_path)
        yield vault_path
        shutil.rmtree(temp_dir)

    def test_sensitive_email_moves_to_pending_approval(self, temp_vault):
        """Sensitive email with reply request should move from Needs_Action to Pending_Approval."""
        task_content = f"""---
subject: Client Pricing Request
from: client@example.com
source: email
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Hi, can you please respond with pricing information for your enterprise plan?
We need this urgently. Please reply by end of week.
"""
        task_path = temp_vault / "Needs_Action" / "pricing_request.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Task should no longer be in Needs_Action
        assert not task_path.exists(), "Sensitive task should be moved out of Needs_Action"

        # Task should be in Pending_Approval
        pending_tasks = list((temp_vault / "Pending_Approval").glob("*.md"))
        task_names = [t.name for t in pending_tasks]
        assert "pricing_request.md" in task_names, "Task should be in Pending_Approval"

    def test_sensitive_task_generates_plan_md(self, temp_vault):
        """Sensitive task processing should generate a plan_*.md file in Pending_Approval."""
        task_content = f"""---
subject: Send Financial Report
from: boss@company.com
source: email
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Please forward the quarterly financial report to the board of directors.
Include the $50000 revenue projections and salary breakdown.
"""
        task_path = temp_vault / "Needs_Action" / "financial_report.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Check that a plan file was created
        plan_files = list((temp_vault / "Pending_Approval").glob("plan_*.md"))
        assert len(plan_files) >= 1, "A Plan.md file should be generated in Pending_Approval"

    def test_plan_md_has_required_sections(self, temp_vault):
        """Generated Plan.md should have Action Steps, Risks, and Expected Outcomes."""
        task_content = f"""---
subject: Client Invoice Payment
from: client@example.com
source: email
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Please process the $5000 invoice payment for the consulting services.
We need your response on this billing matter immediately.
"""
        task_path = temp_vault / "Needs_Action" / "invoice_task.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        plan_files = list((temp_vault / "Pending_Approval").glob("plan_*.md"))
        assert len(plan_files) >= 1, "Plan.md should be generated for sensitive task"

        plan_content = plan_files[0].read_text(encoding="utf-8")
        assert "Action Steps" in plan_content, "Plan should have Action Steps section"
        assert "Risks" in plan_content, "Plan should have Risks section"
        assert "Expected Outcomes" in plan_content or "Outcomes" in plan_content, "Plan should have Expected Outcomes"

    def test_simple_task_still_moves_to_done(self, temp_vault):
        """Simple newsletter email should still be processed normally (no regression)."""
        task_content = f"""---
subject: Weekly Newsletter Digest
from: newsletter@company.com
source: email
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Here is your weekly newsletter with company updates and announcements.
This is an FYI only digest with general information.
"""
        task_path = temp_vault / "Needs_Action" / "newsletter.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Simple task should be in Done
        assert not task_path.exists(), "Simple task should be moved from Needs_Action"
        assert (temp_vault / "Done" / "newsletter.md").exists(), "Simple task should be in Done"

    def test_mixed_tasks_processed_correctly(self, temp_vault):
        """One simple + one sensitive task: simple goes to Done, sensitive to Pending_Approval."""
        # Simple task (avoid words that trigger sensitivity patterns)
        simple_content = f"""---
subject: Monthly Newsletter
from: newsletter@auto.com
source: email
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Your monthly newsletter with general company news. FYI only.
"""
        simple_path = temp_vault / "Needs_Action" / "simple_newsletter.md"
        simple_path.write_text(simple_content)

        # Sensitive task
        sensitive_content = f"""---
subject: Urgent Reply Needed
from: client@important.com
source: email
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Please respond with the project timeline. We are waiting for your response.
Action required immediately.
"""
        sensitive_path = temp_vault / "Needs_Action" / "urgent_reply.md"
        sensitive_path.write_text(sensitive_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Simple should be in Done
        assert (temp_vault / "Done" / "simple_newsletter.md").exists(), "Simple task should be in Done"

        # Sensitive should be in Pending_Approval
        pending_tasks = [t.name for t in (temp_vault / "Pending_Approval").glob("*.md")]
        assert "urgent_reply.md" in pending_tasks, "Sensitive task should be in Pending_Approval"

    def test_whatsapp_sensitive_task_detected(self, temp_vault):
        """WhatsApp task with sensitive content should go to Pending_Approval."""
        task_content = f"""---
subject: Send confidential financial report
from: +15557654321
source: whatsapp
date: {datetime.now().isoformat()}
status: needs_action
---

## Content
Please send me the confidential financial report for Q4 2025.
Include salary information and revenue projections.
"""
        task_path = temp_vault / "Needs_Action" / "whatsapp_sensitive.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # WhatsApp sensitive task should be in Pending_Approval
        assert not task_path.exists(), "Task should be moved from Needs_Action"
        pending_tasks = [t.name for t in (temp_vault / "Pending_Approval").glob("*.md")]
        assert "whatsapp_sensitive.md" in pending_tasks, "WhatsApp sensitive task should be in Pending_Approval"
