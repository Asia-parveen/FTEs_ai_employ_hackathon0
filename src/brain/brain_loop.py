"""Brain loop orchestrator - main processing loop for tasks."""

from pathlib import Path
from dataclasses import dataclass, field
from datetime import datetime
import time
import re

from .handbook import load_handbook, HandbookError, HandbookRules
from .classifier import classify_task, Classification
from .processor import process_simple_task, process_sensitive_task, ProcessingResult
from .file_ops import move_task, append_processing_notes, get_task_status, sync_frontmatter_status
from .scanner import TaskScanner
from ..logging.logger import DailyLogger, Severity
from ..mcp.mcp_interface import MCPInterface, MCPEmailAction


@dataclass
class BrainLoopResult:
    """Result of a brain loop run."""

    tasks_found: int = 0
    tasks_processed: int = 0
    tasks_skipped: int = 0
    errors: list[str] = field(default_factory=list)
    processed_tasks: list[str] = field(default_factory=list)
    handbook_error: str | None = None  # Set when handbook is invalid/missing

    @property
    def success(self) -> bool:
        """Check if run completed without fatal errors."""
        # Handbook error is always a fatal failure
        if self.handbook_error is not None:
            return False
        return len(self.errors) == 0 or self.tasks_processed > 0

    @property
    def halted(self) -> bool:
        """Check if processing was halted due to handbook error."""
        return self.handbook_error is not None


class BrainLoop:
    """Main brain loop for processing tasks."""

    def __init__(self, vault_path: str | Path):
        """
        Initialize the brain loop.

        Args:
            vault_path: Path to vault root
        """
        self.vault_path = Path(vault_path)
        self.logger = DailyLogger(self.vault_path)
        self._handbook: HandbookRules | None = None

    def _load_handbook(self) -> HandbookRules:
        """Load handbook rules, with caching."""
        if self._handbook is None:
            self._handbook = load_handbook(self.vault_path)
        return self._handbook

    def _get_needs_action_tasks(self) -> list[Path]:
        """Get all task files in Needs_Action folder."""
        needs_action = self.vault_path / "Needs_Action"
        if not needs_action.exists():
            return []
        return list(needs_action.glob("*.md"))

    def _get_approved_tasks(self) -> list[Path]:
        """Get all task files in Approved folder."""
        approved = self.vault_path / "Approved"
        if not approved.exists():
            return []
        return list(approved.glob("*.md"))

    def _get_pending_approval_tasks(self) -> list[Path]:
        """Get all task files in Pending_Approval folder."""
        pending = self.vault_path / "Pending_Approval"
        if not pending.exists():
            return []
        return list(pending.glob("*.md"))

    def _get_done_tasks(self) -> list[Path]:
        """Get all task files in Done folder."""
        done = self.vault_path / "Done"
        if not done.exists():
            return []
        return list(done.glob("*.md"))

    def _detect_rejections(self, dry_run: bool) -> int:
        """
        Detect tasks rejected by CEO (moved from Pending_Approval to Done directly).

        A task in /Done/ with frontmatter status 'pending_approval' indicates it was
        manually moved by the CEO as a rejection signal.

        Returns:
            Number of rejections detected
        """
        rejections = 0
        for task_path in self._get_done_tasks():
            try:
                status = get_task_status(task_path)
                if status == "pending_approval":
                    # This task was moved from Pending_Approval to Done = rejection
                    rejections += 1

                    self.logger.log_approval_denied(
                        task_filename=task_path.name,
                        reason="Task moved from Pending_Approval to Done by CEO (rejection)",
                    )

                    if not dry_run:
                        # Sync frontmatter status to 'done'
                        sync_frontmatter_status(task_path)

                        # Append rejection notes
                        append_processing_notes(
                            task_path=task_path,
                            action="rejection",
                            outcome="Task rejected by CEO",
                            response_text="**Rejected**: CEO moved task from /Pending_Approval/ to /Done/ without approval.",
                        )
            except Exception as e:
                self.logger.log_error(
                    error_type="RejectionDetectionError",
                    context=f"Checking rejection for {task_path.name}",
                    details=str(e),
                    action_taken="Skipping this task",
                    severity=Severity.WARNING,
                )

        return rejections

    def _validate_plan_md(self, task_path: Path) -> tuple[bool, str | None]:
        """
        Validate that a Plan.md exists for an approved task.

        Searches Pending_Approval for a plan file matching the task.
        Supports both naming conventions:
          - {task_stem}_plan.md  (manual/test convention)
          - plan_{timestamp}_{task_stem}_{action}.md  (PlanGenerator convention)

        Returns:
            Tuple of (is_valid, error_message)
        """
        pending_dir = self.vault_path / "Pending_Approval"
        task_stem = task_path.stem

        # Try exact match first: {task_stem}_plan.md
        exact_plan = pending_dir / f"{task_stem}_plan.md"
        if exact_plan.exists():
            plan_path = exact_plan
        else:
            # Search for PlanGenerator convention: plan_*_{task_stem}_*.md
            matching_plans = list(pending_dir.glob(f"plan_*{task_stem}*.md"))
            if matching_plans:
                plan_path = matching_plans[0]  # Use first match
            else:
                return False, f"No Plan.md found for task: {task_stem}"

        # Verify Plan.md has required sections
        try:
            plan_content = plan_path.read_text(encoding="utf-8")
            required_sections = ["Proposed Action Steps", "Risks", "Expected Outcomes"]
            missing_sections = []

            for section in required_sections:
                if f"## {section}" not in plan_content:
                    missing_sections.append(section)

            if missing_sections:
                return False, f"Plan.md missing sections: {', '.join(missing_sections)}"

            return True, None
        except Exception as e:
            return False, f"Error reading Plan.md: {str(e)}"

    def _process_approved_task(
        self,
        task_path: Path,
        handbook: HandbookRules,
        dry_run: bool,
    ) -> dict:
        """
        Process a single approved task from the Approved folder.

        Returns:
            dict with 'success', 'skipped', 'error' keys
        """
        start_time = time.time()
        task_name = task_path.name

        try:
            # Location-aware check: verify task is still in Approved
            if not task_path.exists():
                # Task was moved or deleted by user - respect that
                return {"success": False, "skipped": True, "reason": "Task no longer exists"}

            if task_path.parent.name != "Approved":
                # Task was moved to another folder - respect user's action
                return {"success": False, "skipped": True, "reason": "Task moved by user"}

            # Read task content
            content = task_path.read_text(encoding="utf-8")

            # Validate Plan.md exists
            is_valid, error_msg = self._validate_plan_md(task_path)
            if not is_valid:
                # Invalid or missing Plan.md - move back to Pending_Approval
                from .processor import move_task_to_folder
                move_task_to_folder(
                    task_path=task_path,
                    target_folder="Pending_Approval",
                    vault_path=self.vault_path,
                    reason=f"Invalid plan: {error_msg}",
                    logger=self.logger,
                )
                return {"success": False, "error": error_msg}

            # Execute approved task via MCP (or DummyMCPClient fallback)
            if not dry_run:
                # Classify to determine action type
                classification = classify_task(content, handbook)

                # Attempt MCP execution for email-related actions
                mcp = MCPInterface()  # Uses DummyMCPClient by default
                mcp_result_dict = {"success": False, "error": "No MCP action needed"}

                if classification.action_type in ("reply", "forward", "send", "external_action"):
                    # Extract email details from task content
                    recipient = ""
                    subject = ""
                    recipient_match = re.search(r"^from:\s*(.+)$", content, re.MULTILINE | re.IGNORECASE)
                    subject_match = re.search(r"^subject:\s*(.+)$", content, re.MULTILINE | re.IGNORECASE)
                    if recipient_match:
                        recipient = recipient_match.group(1).strip()
                    if subject_match:
                        subject = subject_match.group(1).strip()

                    action = MCPEmailAction(
                        recipient=recipient,
                        subject=f"Re: {subject}",
                        body=f"Approved response for task: {task_name}",
                        task_id=task_path.stem,
                    )
                    execution_result = mcp.execute_email_action(action)
                    mcp_result_dict = {
                        "success": execution_result.success,
                        "message_id": execution_result.message_id,
                        "error": execution_result.error,
                    }

                    # Log MCP execution
                    self.logger.log_mcp_execution(
                        task_filename=task_name,
                        execution_result=mcp_result_dict,
                    )

                # Log approval granted
                self.logger.log_approval_granted(
                    task_filename=task_name,
                )

                # Append execution notes
                mcp_note = (
                    f"MCP Result: {mcp_result_dict.get('error', 'N/A')}"
                    if not mcp_result_dict.get("success")
                    else f"MCP Success: message_id={mcp_result_dict.get('message_id')}"
                )
                append_processing_notes(
                    task_path=task_path,
                    action="approved_execution",
                    outcome="Task executed as per approved plan",
                    response_text=f"Task was reviewed and approved by CEO. Executed per Plan.md.\n{mcp_note}",
                )

                # Move to Done
                move_task(task_path, "Done", self.vault_path)

            # Log success
            duration = time.time() - start_time
            self.logger.log_task_processed(
                task_filename=task_name,
                classification="Approved (Plan.md)",
                action="approved_execution",
                outcome=f"Moved to /Done" if not dry_run else "Dry run - no changes",
                duration_seconds=duration,
            )

            return {"success": True}

        except Exception as e:
            error_msg = f"Error processing approved task {task_name}: {e}"
            self.logger.log_error(
                error_type="ApprovedTaskError",
                context=f"Processing {task_name}",
                details=str(e),
                action_taken="Task remains in /Approved/ folder",
                severity=Severity.ERROR,
            )
            return {"success": False, "error": error_msg}

    def _write_handbook_warning(self, error_details: str) -> None:
        """
        Write a warning status file when handbook is invalid.

        This file can be read by the dashboard to show a warning to the user.
        The file is placed in the vault root for visibility.
        """
        warning_path = self.vault_path / ".handbook_warning"
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        content = f"""HANDBOOK ERROR - PROCESSING HALTED
==================================
Timestamp: {timestamp}
Error: {error_details}

ACTION REQUIRED:
Fix Company_Handbook.md to resume task processing.
This warning will be cleared automatically when handbook is valid.
"""
        try:
            warning_path.write_text(content, encoding="utf-8")
        except OSError:
            # If we can't write the warning file, just log it (already logged to daily log)
            pass

    def _clear_handbook_warning(self) -> None:
        """Remove handbook warning file if it exists."""
        warning_path = self.vault_path / ".handbook_warning"
        try:
            if warning_path.exists():
                warning_path.unlink()
        except OSError:
            pass

    def run(self, dry_run: bool = False) -> BrainLoopResult:
        """
        Run the brain loop to process tasks.

        Args:
            dry_run: If True, don't modify files

        Returns:
            BrainLoopResult with statistics
        """
        result = BrainLoopResult()
        start_time = time.time()

        # Log system start
        needs_action_count = len(self._get_needs_action_tasks())
        self.logger.log_system_start(f"{needs_action_count} tasks in Needs_Action")

        # Load handbook - CRITICAL: Cannot process any tasks without valid handbook
        try:
            handbook = self._load_handbook()
            # Handbook loaded successfully - clear any previous warning
            self._clear_handbook_warning()
        except HandbookError as e:
            error_msg = f"CRITICAL: Cannot load handbook: {e}"
            result.handbook_error = str(e)
            result.errors.append(error_msg)
            self.logger.log_error(
                error_type="Handbook Error",
                context="Loading Company_Handbook.md",
                details=str(e),
                action_taken="ALL PROCESSING HALTED - No tasks will be processed until handbook is fixed",
                severity=Severity.CRITICAL,
            )
            # Write warning status file for dashboard visibility
            self._write_handbook_warning(str(e))
            return result

        # Check for tasks in Pending_Approval and log count (they will be skipped automatically)
        pending_approval_count = len(self._get_pending_approval_tasks())
        if pending_approval_count > 0:
            self.logger.log_info(
                f"INFO: {pending_approval_count} task(s) in Pending_Approval - waiting for CEO approval",
                severity=Severity.INFO
            )

        # Process tasks from Needs_Action
        tasks = self._get_needs_action_tasks()
        result.tasks_found = len(tasks)

        if tasks:
            # Process each Needs_Action task
            for task_path in tasks:
                task_result = self._process_single_task(
                    task_path=task_path,
                    handbook=handbook,
                    dry_run=dry_run,
                )

                if task_result["success"]:
                    result.tasks_processed += 1
                    result.processed_tasks.append(task_path.name)
                elif task_result.get("skipped"):
                    result.tasks_skipped += 1
                else:
                    if task_result.get("error"):
                        result.errors.append(task_result["error"])

        # Check for approved tasks and process them
        approved_tasks = self._get_approved_tasks()
        if approved_tasks:
            self.logger.log_info(
                f"INFO: {len(approved_tasks)} task(s) in Approved - executing",
                severity=Severity.INFO
            )

            for task_path in approved_tasks:
                task_result = self._process_approved_task(
                    task_path=task_path,
                    handbook=handbook,
                    dry_run=dry_run,
                )

                if task_result["success"]:
                    result.tasks_processed += 1
                    result.processed_tasks.append(task_path.name)
                elif task_result.get("skipped"):
                    result.tasks_skipped += 1
                else:
                    if task_result.get("error"):
                        result.errors.append(task_result["error"])

        # Detect rejected tasks (Pending_Approval -> Done by CEO)
        rejections = self._detect_rejections(dry_run=dry_run)
        if rejections > 0:
            self.logger.log_info(
                f"INFO: {rejections} task(s) detected as rejected by CEO",
                severity=Severity.INFO,
            )

        # Log system end
        duration = time.time() - start_time
        self.logger.log_system_end(
            tasks_processed=result.tasks_processed,
            errors=len(result.errors),
            duration_seconds=duration,
        )

        return result

    def _process_single_task(
        self,
        task_path: Path,
        handbook: HandbookRules,
        dry_run: bool,
    ) -> dict:
        """
        Process a single task.

        Returns:
            dict with 'success', 'skipped', 'error' keys
        """
        start_time = time.time()
        task_name = task_path.name

        try:
            # Location-aware check: verify task is still in Needs_Action
            # (user may have manually moved it since we listed tasks)
            if not task_path.exists():
                # Task was moved or deleted by user - respect that
                return {"success": False, "skipped": True, "reason": "Task no longer exists"}

            if task_path.parent.name != "Needs_Action":
                # Task was moved to another folder - respect user's action
                return {"success": False, "skipped": True, "reason": "Task moved by user"}

            # Read task content
            content = task_path.read_text(encoding="utf-8")

            # Classify the task
            classification = classify_task(content, handbook)

            # Check if simple or sensitive
            if classification.is_sensitive:
                # Silver Tier: Route sensitive tasks through approval workflow
                sensitive_result = process_sensitive_task(
                    task_content=content,
                    classification=classification,
                    task_path=task_path,
                    vault_path=self.vault_path,
                    logger=self.logger,
                )

                if sensitive_result.success:
                    # Log the sensitive task routing
                    duration = time.time() - start_time
                    self.logger.log_task_processed(
                        task_filename=task_name,
                        classification=f"Sensitive ({classification.action_type})",
                        action=sensitive_result.action_taken,
                        outcome=sensitive_result.outcome,
                        duration_seconds=duration,
                    )
                    return {"success": True}
                else:
                    error_msg = f"Failed to process sensitive task {task_name}: {sensitive_result.error}"
                    self.logger.log_error(
                        error_type="SensitiveTaskError",
                        context=f"Processing sensitive task {task_name}",
                        details=sensitive_result.error or "Unknown error",
                        action_taken="Task remains in Needs_Action",
                        severity=Severity.ERROR,
                    )
                    return {"success": False, "error": error_msg}

            # Process simple task
            processing_result = process_simple_task(content, classification)

            if not processing_result.success:
                error_msg = f"Failed to process {task_name}: {processing_result.error}"
                self.logger.log_error(
                    error_type="Processing Error",
                    context=f"Processing {task_name}",
                    details=processing_result.error or "Unknown error",
                    action_taken="Task skipped",
                    severity=Severity.ERROR,
                )
                return {"success": False, "error": error_msg}

            if not dry_run:
                # Append processing notes
                append_processing_notes(
                    task_path=task_path,
                    action=processing_result.action_taken,
                    outcome=processing_result.outcome,
                    response_text=processing_result.response_text,
                )

                # Move to Done
                move_task(task_path, "Done", self.vault_path)

            # Log success
            duration = time.time() - start_time
            self.logger.log_task_processed(
                task_filename=task_name,
                classification=f"Simple ({classification.action_type})",
                action=processing_result.action_taken,
                outcome=f"Moved to /Done" if not dry_run else "Dry run - no changes",
                duration_seconds=duration,
            )

            return {"success": True}

        except Exception as e:
            error_msg = f"Error processing {task_name}: {e}"
            self.logger.log_error(
                error_type="Unexpected Error",
                context=f"Processing {task_name}",
                details=str(e),
                action_taken="Task skipped",
                severity=Severity.ERROR,
            )
            return {"success": False, "error": error_msg}


def run_brain_loop(
    vault_path: str | Path,
    dry_run: bool = False,
) -> BrainLoopResult:
    """
    Convenience function to run the brain loop.

    Args:
        vault_path: Path to vault root
        dry_run: If True, don't modify files

    Returns:
        BrainLoopResult with statistics
    """
    brain = BrainLoop(vault_path)
    return brain.run(dry_run=dry_run)
