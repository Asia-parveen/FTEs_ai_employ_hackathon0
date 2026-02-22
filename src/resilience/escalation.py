"""Escalation Manager - TASK-016d

Routes classified errors to the right handler based on severity and category.
Integrates with Financial Governance for monetary error escalation.
"""

import json
import logging
from datetime import datetime, date, timedelta
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

from src.resilience.error_handler import ClassifiedError, ErrorCategory, ErrorSeverity

logger = logging.getLogger(__name__)


class EscalationLevel(Enum):
    """Who/what gets notified."""
    AUTO_RESOLVE = "auto_resolve"   # System handles automatically
    LOG_ONLY = "log_only"           # Log and continue
    NOTIFY_TEAM = "notify_team"     # Alert ops team
    NOTIFY_MANAGER = "notify_manager"  # Alert manager
    NOTIFY_CEO = "notify_ceo"       # Alert CEO / exec
    EMERGENCY = "emergency"         # Trigger safe mode / halt


@dataclass
class EscalationRule:
    """Maps (category, severity) pairs to escalation behaviour."""
    category: Optional[ErrorCategory]  # None = any category
    severity: ErrorSeverity
    level: EscalationLevel
    auto_resolve_action: Optional[str] = None  # Description of auto-resolve
    cooldown_seconds: int = 300  # Prevent duplicate escalations within window


@dataclass
class EscalationEvent:
    error: ClassifiedError
    level: EscalationLevel
    rule_matched: str
    timestamp: datetime = field(default_factory=datetime.now)
    resolved: bool = False
    resolution_notes: str = ""

    def to_dict(self) -> dict:
        return {
            "error_type": self.error.error_type,
            "category": self.error.category.value,
            "severity": self.error.severity.value,
            "level": self.level.value,
            "rule_matched": self.rule_matched,
            "timestamp": self.timestamp.isoformat(),
            "resolved": self.resolved,
            "message": self.error.message,
        }


# Default escalation matrix
_DEFAULT_RULES: list[EscalationRule] = [
    # Critical → emergency regardless of category
    EscalationRule(None, ErrorSeverity.CRITICAL, EscalationLevel.EMERGENCY, cooldown_seconds=0),
    # Financial high → CEO
    EscalationRule(ErrorCategory.FINANCIAL, ErrorSeverity.HIGH, EscalationLevel.NOTIFY_CEO),
    # Authorization high → manager
    EscalationRule(ErrorCategory.AUTHORIZATION, ErrorSeverity.HIGH, EscalationLevel.NOTIFY_MANAGER),
    # Infrastructure high → team
    EscalationRule(ErrorCategory.INFRASTRUCTURE, ErrorSeverity.HIGH, EscalationLevel.NOTIFY_TEAM),
    # External API high → team
    EscalationRule(ErrorCategory.EXTERNAL_API, ErrorSeverity.HIGH, EscalationLevel.NOTIFY_TEAM),
    # Data integrity medium → team
    EscalationRule(ErrorCategory.DATA_INTEGRITY, ErrorSeverity.MEDIUM, EscalationLevel.NOTIFY_TEAM),
    # Medium transient → log only
    EscalationRule(ErrorCategory.TRANSIENT, ErrorSeverity.MEDIUM, EscalationLevel.LOG_ONLY),
    # Low anything → auto-resolve
    EscalationRule(None, ErrorSeverity.LOW, EscalationLevel.AUTO_RESOLVE, auto_resolve_action="retry"),
    # Medium fallback → log
    EscalationRule(None, ErrorSeverity.MEDIUM, EscalationLevel.LOG_ONLY),
    # High fallback → team
    EscalationRule(None, ErrorSeverity.HIGH, EscalationLevel.NOTIFY_TEAM),
]


class EscalationManager:
    """Routes errors through the escalation matrix.

    Supports:
    - Configurable rules with category/severity matching
    - Cooldown windows to suppress duplicate notifications
    - Callback hooks for each escalation level
    - Vault-based audit trail
    """

    def __init__(
        self,
        vault_path: Optional[Path] = None,
        rules: Optional[list[EscalationRule]] = None,
        mode_manager=None,
    ):
        self._vault_path = vault_path
        self._rules = rules or list(_DEFAULT_RULES)
        self._mode_manager = mode_manager
        self._callbacks: dict[EscalationLevel, list[Callable]] = {}
        self._recent_escalations: list[EscalationEvent] = []
        self._cooldown_tracker: dict[str, datetime] = {}  # key -> last escalation time

    # ── Configuration ────────────────────────────────────

    def add_rule(self, rule: EscalationRule) -> None:
        """Insert a rule at the front (highest priority)."""
        self._rules.insert(0, rule)

    def on_escalation(self, level: EscalationLevel, callback: Callable) -> None:
        """Register a callback for a specific escalation level.

        Callback signature: ``callback(event: EscalationEvent) -> None``
        """
        self._callbacks.setdefault(level, []).append(callback)

    # ── Core logic ───────────────────────────────────────

    def escalate(self, error: ClassifiedError) -> EscalationEvent:
        """Determine escalation level, fire callbacks, persist event."""
        rule = self._match_rule(error)
        level = rule.level if rule else EscalationLevel.LOG_ONLY

        event = EscalationEvent(
            error=error,
            level=level,
            rule_matched=self._rule_description(rule),
        )

        # Cooldown check
        cooldown_key = f"{error.category.value}:{error.severity.value}"
        cooldown_secs = rule.cooldown_seconds if rule else 300
        if self._is_in_cooldown(cooldown_key, cooldown_secs):
            logger.debug(f"Escalation suppressed (cooldown): {cooldown_key}")
            event.resolved = True
            event.resolution_notes = "suppressed_by_cooldown"
            self._recent_escalations.append(event)
            return event

        self._cooldown_tracker[cooldown_key] = datetime.now()
        self._recent_escalations.append(event)

        # Fire callbacks
        for cb in self._callbacks.get(level, []):
            try:
                cb(event)
            except Exception as e:
                logger.error(f"Escalation callback failed: {e}")

        # Trigger emergency stop on EMERGENCY level
        if level == EscalationLevel.EMERGENCY and self._mode_manager:
            try:
                self._mode_manager.emergency_stop(
                    f"Escalation EMERGENCY: {error.category.value}/{error.severity.value} - {error.message}"
                )
            except Exception as e:
                logger.error(f"Failed to trigger emergency stop: {e}")

        # Persist
        if self._vault_path:
            self._persist_event(event)

        logger.log(
            self._log_level(level),
            f"Escalated [{level.value}] {error.category.value}/{error.severity.value}: "
            f"{error.message}",
        )

        return event

    def get_recent_events(
        self, level: Optional[EscalationLevel] = None, limit: int = 50
    ) -> list[EscalationEvent]:
        events = self._recent_escalations
        if level:
            events = [e for e in events if e.level == level]
        return events[-limit:]

    def get_unresolved_count(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for e in self._recent_escalations:
            if not e.resolved:
                key = e.level.value
                counts[key] = counts.get(key, 0) + 1
        return counts

    # ── Helpers ──────────────────────────────────────────

    def _match_rule(self, error: ClassifiedError) -> Optional[EscalationRule]:
        for rule in self._rules:
            if rule.category is not None and rule.category != error.category:
                continue
            if rule.severity != error.severity:
                continue
            return rule
        return None

    def _is_in_cooldown(self, key: str, cooldown_seconds: int) -> bool:
        last = self._cooldown_tracker.get(key)
        if not last:
            return False
        elapsed = (datetime.now() - last).total_seconds()
        return elapsed < cooldown_seconds

    @staticmethod
    def _rule_description(rule: Optional[EscalationRule]) -> str:
        if not rule:
            return "default_fallback"
        cat = rule.category.value if rule.category else "*"
        return f"{cat}/{rule.severity.value}->{rule.level.value}"

    @staticmethod
    def _log_level(level: EscalationLevel) -> int:
        return {
            EscalationLevel.AUTO_RESOLVE: logging.DEBUG,
            EscalationLevel.LOG_ONLY: logging.INFO,
            EscalationLevel.NOTIFY_TEAM: logging.WARNING,
            EscalationLevel.NOTIFY_MANAGER: logging.WARNING,
            EscalationLevel.NOTIFY_CEO: logging.ERROR,
            EscalationLevel.EMERGENCY: logging.CRITICAL,
        }.get(level, logging.WARNING)

    def _persist_event(self, event: EscalationEvent) -> None:
        audit_dir = self._vault_path / "audit_logs" / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        path = audit_dir / f"escalations-{today}.jsonl"
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event.to_dict()) + "\n")
