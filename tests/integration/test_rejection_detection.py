"""Integration test for CEO rejection detection (User Story 2 - rejection path)."""

import pytest
import tempfile
import shutil
from pathlib import Path
from datetime import datetime
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.brain.brain_loop import BrainLoop, BrainLoopResult
from src.vault.init_vault import init_vault
from src.brain.file_ops import get_task_status


class TestRejectionDetection:
    """Test rejection detection: CEO moves task from Pending_Approval to Done."""

    @pytest.fixture
    def temp_vault(self):
        """Create a temporary vault directory."""
        temp_dir = tempfile.mkdtemp()
        vault_path = Path(temp_dir) / "vault"
        vault_path.mkdir()
        init_vault(vault_path)
        yield vault_path
        shutil.rmtree(temp_dir)

    def test_rejected_task_detected(self, temp_vault):
        """Task in Done with status: pending_approval should be detected as rejected."""
        # Simulate CEO rejection: task in Done with pending_approval status
        task_content = """---
subject: Rejected Task
from: test@example.com
source: email
status: pending_approval
---

## Content
This task was rejected by CEO.
"""
        task_path = temp_vault / "Done" / "rejected_task.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Check that status was synced to 'done'
        updated_status = get_task_status(task_path)
        assert updated_status == "done", "Rejected task status should be synced to 'done'"

    def test_rejected_task_has_rejection_notes(self, temp_vault):
        """Rejected task should have rejection processing notes appended."""
        task_content = """---
subject: Another Rejected Task
from: test@example.com
source: email
status: pending_approval
---

## Content
This task was also rejected.
"""
        task_path = temp_vault / "Done" / "another_rejected.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        content = task_path.read_text(encoding="utf-8")
        assert "Rejected" in content, "Should have rejection note"
        assert "rejection" in content.lower(), "Should mention rejection"

    def test_normal_done_task_not_flagged(self, temp_vault):
        """Task in Done with status: done should NOT be flagged as rejected."""
        task_content = """---
subject: Normal Done Task
from: test@example.com
source: email
status: done
---

## Content
This task was processed normally.
"""
        task_path = temp_vault / "Done" / "normal_done.md"
        task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # Content should NOT have rejection notes
        content = task_path.read_text(encoding="utf-8")
        assert "Rejected" not in content, "Normal done task should not have rejection notes"

    def test_multiple_rejections_detected(self, temp_vault):
        """Multiple rejected tasks should all be detected."""
        for i in range(3):
            task_content = f"""---
subject: Rejected Task {i+1}
from: test@example.com
source: email
status: pending_approval
---

## Content
Rejected task number {i+1}.
"""
            task_path = temp_vault / "Done" / f"rejected_{i+1}.md"
            task_path.write_text(task_content)

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # All three should have their status synced
        for i in range(3):
            task_path = temp_vault / "Done" / f"rejected_{i+1}.md"
            status = get_task_status(task_path)
            assert status == "done", f"Rejected task {i+1} should have status synced to done"

    def test_rejected_task_status_synced(self, temp_vault):
        """After rejection detection, frontmatter status should be updated to 'done'."""
        task_content = """---
subject: Status Sync Test
from: test@example.com
source: email
status: pending_approval
---

## Content
Testing status sync after rejection.
"""
        task_path = temp_vault / "Done" / "status_sync_test.md"
        task_path.write_text(task_content)

        # Verify initial status
        assert get_task_status(task_path) == "pending_approval"

        brain = BrainLoop(temp_vault)
        result = brain.run()

        # After brain loop, status should be synced
        assert get_task_status(task_path) == "done"
