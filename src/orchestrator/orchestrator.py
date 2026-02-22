"""Gold Tier Orchestrator - TASK-006
Production-grade orchestrator implementation for Gold Tier v2.0.0
"""

import asyncio
import logging
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
import time
from datetime import datetime
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class Task:
    id: str
    name: str
    function: Callable
    args: tuple = field(default_factory=tuple)
    kwargs: dict = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    priority: int = 0
    timeout: Optional[int] = None
    created_at: datetime = field(default_factory=datetime.now)
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    result: Optional[Any] = None
    error: Optional[Exception] = None
    status: TaskStatus = TaskStatus.PENDING


class TaskManager:
    """Manages individual tasks within the orchestration system"""

    def __init__(self):
        self._tasks: Dict[str, Task] = {}
        self._executor = ThreadPoolExecutor(max_workers=10)

    def register_task(self, task: Task) -> None:
        """Register a new task with the manager"""
        self._tasks[task.id] = task
        logger.info(f"Registered task {task.id}: {task.name}")

    def get_task(self, task_id: str) -> Optional[Task]:
        """Retrieve a task by ID"""
        return self._tasks.get(task_id)

    def get_tasks_by_status(self, status: TaskStatus) -> List[Task]:
        """Get all tasks with a specific status"""
        return [task for task in self._tasks.values() if task.status == status]

    def update_task_status(self, task_id: str, status: TaskStatus) -> bool:
        """Update the status of a task"""
        if task_id in self._tasks:
            self._tasks[task_id].status = status
            if status == TaskStatus.RUNNING:
                self._tasks[task_id].started_at = datetime.now()
            elif status in [TaskStatus.COMPLETED, TaskStatus.FAILED]:
                self._tasks[task_id].completed_at = datetime.now()
            return True
        return False

    def execute_task_sync(self, task: Task) -> Any:
        """Execute a single task synchronously"""
        try:
            self.update_task_status(task.id, TaskStatus.RUNNING)
            logger.info(f"Starting task {task.id}: {task.name}")

            result = task.function(*task.args, **task.kwargs)
            task.result = result
            self.update_task_status(task.id, TaskStatus.COMPLETED)
            logger.info(f"Completed task {task.id}: {task.name}")
            return result
        except Exception as e:
            task.error = e
            self.update_task_status(task.id, TaskStatus.FAILED)
            logger.error(f"Failed task {task.id}: {task.name} - {str(e)}")
            raise


class WorkflowEngine:
    """Handles workflow execution and dependency management"""

    def __init__(self, task_manager: TaskManager):
        self.task_manager = task_manager
        self._running_workflows: List[str] = []

    def validate_dependencies(self, task: Task) -> bool:
        """Validate that all dependencies for a task are satisfied"""
        for dep_id in task.dependencies:
            dep_task = self.task_manager.get_task(dep_id)
            if not dep_task or dep_task.status != TaskStatus.COMPLETED:
                logger.warning(f"Dependency {dep_id} not satisfied for task {task.id}")
                return False
        return True

    def get_ready_tasks(self) -> List[Task]:
        """Get all tasks that are ready to run (dependencies satisfied, not running)"""
        ready_tasks = []
        for task in self.task_manager._tasks.values():
            if (task.status == TaskStatus.PENDING and
                self.validate_dependencies(task)):
                ready_tasks.append(task)
        return sorted(ready_tasks, key=lambda t: t.priority, reverse=True)

    async def execute_workflow_async(self, workflow_id: str) -> bool:
        """Execute a workflow asynchronously"""
        logger.info(f"Starting workflow execution: {workflow_id}")
        self._running_workflows.append(workflow_id)

        try:
            # Execute tasks until all are completed or failed
            completed_count = 0
            total_tasks = len(self.task_manager._tasks)

            while completed_count < total_tasks:
                ready_tasks = self.get_ready_tasks()

                if not ready_tasks:
                    # Check if any tasks are stuck in running state
                    running_tasks = self.task_manager.get_tasks_by_status(TaskStatus.RUNNING)
                    if not running_tasks:
                        logger.warning("No ready tasks and no running tasks - possible deadlock")
                        break
                    await asyncio.sleep(0.1)
                    continue

                # Execute ready tasks concurrently
                for task in ready_tasks:
                    try:
                        # Run task in thread pool to handle blocking operations
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(
                            self.task_manager._executor,
                            self.task_manager.execute_task_sync,
                            task
                        )
                    except Exception as e:
                        logger.error(f"Error executing task {task.id}: {str(e)}")

                # Count completed tasks
                completed_tasks = self.task_manager.get_tasks_by_status(TaskStatus.COMPLETED)
                failed_tasks = self.task_manager.get_tasks_by_status(TaskStatus.FAILED)
                completed_count = len(completed_tasks) + len(failed_tasks)

                await asyncio.sleep(0.05)  # Small delay to prevent busy waiting

            logger.info(f"Workflow completed: {workflow_id}")
            return True

        except Exception as e:
            logger.error(f"Workflow failed: {workflow_id} - {str(e)}")
            return False
        finally:
            if workflow_id in self._running_workflows:
                self._running_workflows.remove(workflow_id)


class Orchestrator:
    """Main orchestrator for Gold Tier v2.0.0"""

    def __init__(self):
        self.task_manager = TaskManager()
        self.workflow_engine = WorkflowEngine(self.task_manager)
        self._initialized = False
        self._shutdown = False

    async def initialize(self):
        """Initialize the orchestrator"""
        if self._initialized:
            return

        logger.info("Initializing Gold Tier Orchestrator (TASK-006)")
        self._initialized = True

    def register_task(self, task: Task) -> None:
        """Register a task with the orchestrator"""
        self.task_manager.register_task(task)

    def create_task(
        self,
        task_id: str,
        name: str,
        function: Callable,
        args: tuple = (),
        kwargs: dict = {},
        dependencies: List[str] = [],
        priority: int = 0,
        timeout: Optional[int] = None
    ) -> Task:
        """Helper method to create and register a task"""
        task = Task(
            id=task_id,
            name=name,
            function=function,
            args=args,
            kwargs=kwargs,
            dependencies=dependencies,
            priority=priority,
            timeout=timeout
        )
        self.register_task(task)
        return task

    async def execute_workflow(self, workflow_id: str = "default-workflow") -> bool:
        """Execute a workflow with registered tasks"""
        if not self._initialized:
            await self.initialize()

        return await self.workflow_engine.execute_workflow_async(workflow_id)

    async def shutdown(self):
        """Shutdown the orchestrator gracefully"""
        logger.info("Shutting down Gold Tier Orchestrator")
        self._shutdown = True
        self.task_manager._executor.shutdown(wait=True)

    def get_task_status(self, task_id: str) -> Optional[TaskStatus]:
        """Get the status of a specific task"""
        task = self.task_manager.get_task(task_id)
        return task.status if task else None

    def get_workflow_status(self) -> Dict[str, int]:
        """Get overall workflow status counts"""
        status_counts = {}
        for status in TaskStatus:
            tasks = self.task_manager.get_tasks_by_status(status)
            status_counts[status.value] = len(tasks)
        return status_counts


class GoldTierOrchestrator:
    """Domain-aware orchestrator wiring the generic engine to Gold Tier modules.

    Connects: Financial, Communications, Subscriptions, Audit, Security.
    """

    def __init__(
        self,
        vault_path: Path,
        mode_manager=None,
        governance=None,
        invoice_service=None,
        payment_service=None,
        communication_service=None,
        subscription_service=None,
        audit_engine=None,
        authorizer=None,
    ):
        self.vault_path = vault_path
        self._mode_manager = mode_manager
        self._governance = governance
        self._invoice_service = invoice_service
        self._payment_service = payment_service
        self._communication_service = communication_service
        self._subscription_service = subscription_service
        self._audit_engine = audit_engine
        self._authorizer = authorizer
        self._orchestrator = Orchestrator()
        self._results: Dict[str, Any] = {}

    async def initialize(self):
        await self._orchestrator.initialize()

    def build_daily_workflow(self) -> None:
        """Register domain tasks for the daily processing workflow."""
        # Task 1: Process communications
        if self._communication_service:
            self._orchestrator.create_task(
                task_id="comms-check",
                name="Process Communications",
                function=self._task_process_communications,
                priority=10,
            )

        # Task 2: Process subscription billing
        if self._subscription_service:
            self._orchestrator.create_task(
                task_id="billing-cycle",
                name="Process Billing Cycle",
                function=self._task_process_billing,
                priority=8,
            )

        # Task 3: Check overdue invoices (depends on billing)
        if self._invoice_service:
            deps = ["billing-cycle"] if self._subscription_service else []
            self._orchestrator.create_task(
                task_id="overdue-check",
                name="Check Overdue Invoices",
                function=self._task_check_overdue,
                dependencies=deps,
                priority=7,
            )

        # Task 4: Run audit (depends on financial tasks)
        if self._audit_engine:
            deps = []
            if self._subscription_service:
                deps.append("billing-cycle")
            if self._invoice_service:
                deps.append("overdue-check")
            self._orchestrator.create_task(
                task_id="weekly-audit",
                name="Run Audit Report",
                function=self._task_run_audit,
                dependencies=deps,
                priority=5,
            )

    async def execute_daily_workflow(self) -> Dict[str, Any]:
        """Execute the daily workflow and return results."""
        await self._orchestrator.execute_workflow("gold-tier-daily")
        return {
            "workflow_status": self._orchestrator.get_workflow_status(),
            "results": dict(self._results),
        }

    async def shutdown(self):
        await self._orchestrator.shutdown()

    # ── Domain task implementations ──────────────────────

    def _check_security(self, resource: str, action: str) -> bool:
        """Check authorization if authorizer is configured."""
        if not self._authorizer:
            return True
        from src.security.authorizer import AuthorizationRequest, Permission
        perm = Permission.EXECUTE if action == "execute" else Permission.WRITE
        request = AuthorizationRequest(
            user_id="system",
            resource=resource,
            action=perm,
            roles=["admin", "system"],
        )
        result = self._authorizer.check_access(request)
        return result.allowed

    def _task_process_communications(self) -> dict:
        stats = self._communication_service.get_stats()
        escalated = self._communication_service.get_escalated()
        result = {
            "stats": stats,
            "escalated_count": len(escalated),
        }
        self._results["communications"] = result
        return result

    def _task_process_billing(self) -> dict:
        if not self._check_security("financial/billing", "execute"):
            result = {"status": "blocked", "reason": "authorization_denied"}
            self._results["billing"] = result
            return result
        billing_results = self._subscription_service.process_billing_cycle()
        churn = self._subscription_service.detect_churn_indicators()
        result = {
            "billing_events": len(billing_results),
            "billing_details": billing_results,
            "churn_indicators": len(churn),
        }
        self._results["billing"] = result
        return result

    def _task_check_overdue(self) -> dict:
        if not self._check_security("financial/invoices", "execute"):
            result = {"status": "blocked", "reason": "authorization_denied"}
            self._results["overdue"] = result
            return result
        overdue = self._invoice_service.check_overdue_invoices()
        reminders = self._invoice_service.get_reminders_due()
        result = {
            "newly_overdue": len(overdue),
            "reminders_due": len(reminders),
        }
        self._results["overdue"] = result
        return result

    def _task_run_audit(self) -> dict:
        report = self._audit_engine.run_weekly_audit()
        result = {
            "status": report.overall_status,
            "kpi_count": len(report.kpis),
            "warnings": len(report.warnings),
        }
        self._results["audit"] = result
        return result