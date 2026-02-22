"""Skill Engine - Core framework for reusable skills.

Provides:
- BaseSkill: Abstract base class for all skills
- SkillRegistry: Discovers and registers skill implementations
- SkillEngine: Executes skills with logging, governance checks, and vault persistence
- SkillResult: Standard result envelope for skill executions
"""

import json
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class SkillCategory(Enum):
    FINANCIAL = "financial"
    COMMUNICATION = "communication"
    AUDIT = "audit"
    SUBSCRIPTION = "subscription"
    SOCIAL_MEDIA = "social_media"
    GOVERNANCE = "governance"
    CUSTOM = "custom"


class SkillStatus(Enum):
    SUCCESS = "success"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"


@dataclass
class SkillResult:
    """Standard result envelope for skill executions."""

    skill_name: str
    status: SkillStatus
    data: Any = None
    error: Optional[str] = None
    execution_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    duration_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "skill_name": self.skill_name,
            "status": self.status.value,
            "data": self.data,
            "error": self.error,
            "execution_id": self.execution_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": self.duration_ms,
        }


class BaseSkill(ABC):
    """Abstract base class for all skills.

    Subclasses must implement:
    - name: unique skill identifier
    - category: SkillCategory enum
    - description: human-readable description
    - execute(**kwargs) -> SkillResult
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique skill identifier."""

    @property
    @abstractmethod
    def category(self) -> SkillCategory:
        """Skill category for grouping."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description."""

    @abstractmethod
    def execute(self, **kwargs) -> SkillResult:
        """Execute the skill with given parameters."""

    def health_check(self) -> bool:
        """Return True if skill is ready to execute."""
        return True


class SkillRegistry:
    """Discovers and registers skill implementations.

    Skills are registered by name and can be looked up by name or category.
    """

    def __init__(self):
        self._skills: dict[str, BaseSkill] = {}

    def register(self, skill: BaseSkill) -> None:
        """Register a skill instance."""
        if skill.name in self._skills:
            logger.warning(f"Overwriting existing skill: {skill.name}")
        self._skills[skill.name] = skill
        logger.info(f"Registered skill: {skill.name} ({skill.category.value})")

    def get(self, name: str) -> Optional[BaseSkill]:
        """Get a skill by name."""
        return self._skills.get(name)

    def list_skills(self) -> list[dict]:
        """List all registered skills with metadata."""
        return [
            {
                "name": s.name,
                "category": s.category.value,
                "description": s.description,
                "healthy": s.health_check(),
            }
            for s in self._skills.values()
        ]

    def get_by_category(self, category: SkillCategory) -> list[BaseSkill]:
        """Get all skills in a category."""
        return [s for s in self._skills.values() if s.category == category]

    @property
    def count(self) -> int:
        return len(self._skills)

    @property
    def skill_names(self) -> list[str]:
        return list(self._skills.keys())


class SkillEngine:
    """Executes skills with logging, governance checks, and vault persistence.

    Wraps skill execution with:
    - Pre-execution capability/mode checks
    - Execution timing and result capture
    - Post-execution logging to vault
    - Error handling and result standardization
    """

    def __init__(
        self,
        vault_path: Path,
        registry: Optional[SkillRegistry] = None,
        mode_manager=None,
    ):
        self.vault_path = vault_path
        self.registry = registry or SkillRegistry()
        self._mode_manager = mode_manager
        self._execution_log: list[dict] = []
        self._skills_dir = vault_path / "skills"

    def register_skill(self, skill: BaseSkill) -> None:
        """Convenience method to register a skill."""
        self.registry.register(skill)

    def execute(self, skill_name: str, **kwargs) -> SkillResult:
        """Execute a skill by name with full lifecycle management."""
        skill = self.registry.get(skill_name)
        if not skill:
            result = SkillResult(
                skill_name=skill_name,
                status=SkillStatus.FAILED,
                error=f"Skill '{skill_name}' not found",
            )
            self._log_execution(result)
            return result

        # Pre-execution health check
        if not skill.health_check():
            result = SkillResult(
                skill_name=skill_name,
                status=SkillStatus.BLOCKED,
                error="Skill health check failed",
            )
            self._log_execution(result)
            return result

        # Execute with timing
        start = datetime.now()
        try:
            result = skill.execute(**kwargs)
            result.started_at = start.isoformat()
            result.completed_at = datetime.now().isoformat()
            result.duration_ms = (datetime.now() - start).total_seconds() * 1000
        except Exception as e:
            result = SkillResult(
                skill_name=skill_name,
                status=SkillStatus.FAILED,
                error=str(e),
                started_at=start.isoformat(),
                completed_at=datetime.now().isoformat(),
                duration_ms=(datetime.now() - start).total_seconds() * 1000,
            )

        self._log_execution(result)
        self._persist_execution(result)
        return result

    def execute_all(self, category: Optional[SkillCategory] = None) -> list[SkillResult]:
        """Execute all skills (optionally filtered by category)."""
        if category:
            skills = self.registry.get_by_category(category)
        else:
            skills = list(self.registry._skills.values())

        results = []
        for skill in skills:
            result = self.execute(skill.name)
            results.append(result)
        return results

    def get_execution_log(self) -> list[dict]:
        """Get all execution records."""
        return list(self._execution_log)

    def get_stats(self) -> dict:
        """Get skill engine statistics."""
        total = len(self._execution_log)
        success = sum(1 for e in self._execution_log if e["status"] == "success")
        failed = sum(1 for e in self._execution_log if e["status"] == "failed")
        return {
            "total_executions": total,
            "successful": success,
            "failed": failed,
            "registered_skills": self.registry.count,
            "skill_names": self.registry.skill_names,
        }

    def _log_execution(self, result: SkillResult) -> None:
        """Record execution in memory log."""
        self._execution_log.append(result.to_dict())

    def _persist_execution(self, result: SkillResult) -> None:
        """Persist execution record to vault."""
        try:
            log_dir = self._skills_dir / "executions"
            log_dir.mkdir(parents=True, exist_ok=True)

            filename = f"{result.execution_id}-{result.skill_name}.json"
            filepath = log_dir / filename

            filepath.write_text(
                json.dumps(result.to_dict(), indent=2, default=str),
                encoding="utf-8",
            )
        except OSError as e:
            logger.warning(f"Failed to persist skill execution: {e}")
