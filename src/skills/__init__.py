"""Reusable Skill Engine for Gold Tier AI Employee.

Provides BaseSkill, SkillRegistry, and SkillEngine for wrapping
existing services as discoverable, logged, reusable skills.
"""

from .engine import BaseSkill, SkillRegistry, SkillEngine, SkillResult

__all__ = ["BaseSkill", "SkillRegistry", "SkillEngine", "SkillResult"]
