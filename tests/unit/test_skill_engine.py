"""Tests for the Skill Engine (BaseSkill, SkillRegistry, SkillEngine)."""

import json
import pytest
from pathlib import Path
from unittest.mock import Mock

from src.skills.engine import (
    BaseSkill,
    SkillCategory,
    SkillEngine,
    SkillRegistry,
    SkillResult,
    SkillStatus,
)


# ── Test fixtures ──────────────────────────────────────────


class DummySkill(BaseSkill):
    """Minimal skill for testing."""

    @property
    def name(self) -> str:
        return "dummy_skill"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.CUSTOM

    @property
    def description(self) -> str:
        return "A dummy skill for testing"

    def execute(self, **kwargs) -> SkillResult:
        return SkillResult(
            skill_name=self.name,
            status=SkillStatus.SUCCESS,
            data={"message": "executed", **kwargs},
        )


class FailingSkill(BaseSkill):
    @property
    def name(self) -> str:
        return "failing_skill"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.CUSTOM

    @property
    def description(self) -> str:
        return "A skill that always fails"

    def execute(self, **kwargs) -> SkillResult:
        raise RuntimeError("Skill execution failed")


class UnhealthySkill(BaseSkill):
    @property
    def name(self) -> str:
        return "unhealthy_skill"

    @property
    def category(self) -> SkillCategory:
        return SkillCategory.CUSTOM

    @property
    def description(self) -> str:
        return "A skill that fails health check"

    def health_check(self) -> bool:
        return False

    def execute(self, **kwargs) -> SkillResult:
        return SkillResult(skill_name=self.name, status=SkillStatus.SUCCESS)


# ── SkillRegistry tests ───────────────────────────────────


class TestSkillRegistry:
    def test_register_and_get(self):
        reg = SkillRegistry()
        skill = DummySkill()
        reg.register(skill)
        assert reg.get("dummy_skill") is skill

    def test_get_unknown_returns_none(self):
        reg = SkillRegistry()
        assert reg.get("nonexistent") is None

    def test_list_skills(self):
        reg = SkillRegistry()
        reg.register(DummySkill())
        listing = reg.list_skills()
        assert len(listing) == 1
        assert listing[0]["name"] == "dummy_skill"
        assert listing[0]["category"] == "custom"
        assert listing[0]["healthy"] is True

    def test_get_by_category(self):
        reg = SkillRegistry()
        reg.register(DummySkill())
        custom = reg.get_by_category(SkillCategory.CUSTOM)
        assert len(custom) == 1
        financial = reg.get_by_category(SkillCategory.FINANCIAL)
        assert len(financial) == 0

    def test_count_and_names(self):
        reg = SkillRegistry()
        reg.register(DummySkill())
        assert reg.count == 1
        assert "dummy_skill" in reg.skill_names

    def test_overwrite_warning(self):
        reg = SkillRegistry()
        reg.register(DummySkill())
        reg.register(DummySkill())  # should overwrite without error
        assert reg.count == 1


# ── SkillEngine tests ─────────────────────────────────────


class TestSkillEngine:
    def test_execute_success(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        result = engine.execute("dummy_skill")
        assert result.status == SkillStatus.SUCCESS
        assert result.data["message"] == "executed"
        assert result.started_at is not None
        assert result.completed_at is not None

    def test_execute_with_kwargs(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        result = engine.execute("dummy_skill", extra="value")
        assert result.data["extra"] == "value"

    def test_execute_unknown_skill(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        result = engine.execute("nonexistent")
        assert result.status == SkillStatus.FAILED
        assert "not found" in result.error

    def test_execute_failing_skill(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(FailingSkill())
        result = engine.execute("failing_skill")
        assert result.status == SkillStatus.FAILED
        assert "failed" in result.error.lower()

    def test_execute_unhealthy_skill(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(UnhealthySkill())
        result = engine.execute("unhealthy_skill")
        assert result.status == SkillStatus.BLOCKED
        assert "health check" in result.error.lower()

    def test_execution_persisted_to_vault(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        result = engine.execute("dummy_skill")
        log_dir = tmp_path / "skills" / "executions"
        assert log_dir.exists()
        files = list(log_dir.glob("*.json"))
        assert len(files) == 1
        data = json.loads(files[0].read_text(encoding="utf-8"))
        assert data["skill_name"] == "dummy_skill"
        assert data["status"] == "success"

    def test_execute_all(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        engine.register_skill(FailingSkill())
        results = engine.execute_all()
        assert len(results) == 2
        statuses = {r.skill_name: r.status for r in results}
        assert statuses["dummy_skill"] == SkillStatus.SUCCESS
        assert statuses["failing_skill"] == SkillStatus.FAILED

    def test_execute_all_by_category(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        results = engine.execute_all(category=SkillCategory.FINANCIAL)
        assert len(results) == 0
        results = engine.execute_all(category=SkillCategory.CUSTOM)
        assert len(results) == 1

    def test_get_stats(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        engine.execute("dummy_skill")
        stats = engine.get_stats()
        assert stats["total_executions"] == 1
        assert stats["successful"] == 1
        assert stats["registered_skills"] == 1

    def test_execution_log(self, tmp_path):
        engine = SkillEngine(vault_path=tmp_path)
        engine.register_skill(DummySkill())
        engine.execute("dummy_skill")
        log = engine.get_execution_log()
        assert len(log) == 1
        assert log[0]["skill_name"] == "dummy_skill"


# ── SkillResult tests ─────────────────────────────────────


class TestSkillResult:
    def test_to_dict(self):
        result = SkillResult(
            skill_name="test",
            status=SkillStatus.SUCCESS,
            data={"key": "value"},
        )
        d = result.to_dict()
        assert d["skill_name"] == "test"
        assert d["status"] == "success"
        assert d["data"]["key"] == "value"

    def test_execution_id_unique(self):
        r1 = SkillResult(skill_name="a", status=SkillStatus.SUCCESS)
        r2 = SkillResult(skill_name="b", status=SkillStatus.SUCCESS)
        assert r1.execution_id != r2.execution_id
