"""Operational Modes Manager - TASK-020

Manages system-wide operational state with defined transitions,
per-mode capability restrictions, and watchdog/governance integration.

Modes:
  NORMAL    -> Full capability; all operations allowed
  DEGRADED  -> Reduced capability; non-essential ops disabled
  SAFE_MODE -> Minimal operations; financial ops halted
  PAUSED    -> All processing suspended; read-only
  RECOVERY  -> Integrity checks running; gradual capability restore
"""

import json
import logging
import threading
from datetime import datetime, date
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class OperationalMode(Enum):
    NORMAL = "normal"
    DEGRADED = "degraded"
    SAFE_MODE = "safe_mode"
    PAUSED = "paused"
    RECOVERY = "recovery"


# ── Valid transitions ────────────────────────────────────

VALID_TRANSITIONS: dict[OperationalMode, list[OperationalMode]] = {
    OperationalMode.NORMAL: [
        OperationalMode.DEGRADED,
        OperationalMode.SAFE_MODE,
        OperationalMode.PAUSED,
    ],
    OperationalMode.DEGRADED: [
        OperationalMode.NORMAL,
        OperationalMode.SAFE_MODE,
        OperationalMode.PAUSED,
    ],
    OperationalMode.SAFE_MODE: [
        OperationalMode.RECOVERY,
        OperationalMode.PAUSED,
    ],
    OperationalMode.PAUSED: [
        OperationalMode.RECOVERY,
        OperationalMode.NORMAL,
    ],
    OperationalMode.RECOVERY: [
        OperationalMode.NORMAL,
        OperationalMode.DEGRADED,
        OperationalMode.SAFE_MODE,
    ],
}


class ModeTransitionError(Exception):
    """Raised on invalid mode transitions."""


# ── Capability definitions ───────────────────────────────

class Capability(Enum):
    """Operations that can be enabled or disabled per mode."""
    PROCESS_EMAILS = "process_emails"
    PROCESS_PAYMENTS = "process_payments"
    CREATE_INVOICES = "create_invoices"
    SEND_INVOICES = "send_invoices"
    ODOO_SYNC = "odoo_sync"
    SOCIAL_MEDIA = "social_media"
    SUBSCRIPTION_BILLING = "subscription_billing"
    APPROVAL_PROCESSING = "approval_processing"
    AUDIT_REPORTS = "audit_reports"
    HEALTH_CHECKS = "health_checks"
    READ_VAULT = "read_vault"
    WRITE_VAULT = "write_vault"


# What is ENABLED in each mode
MODE_CAPABILITIES: dict[OperationalMode, set[Capability]] = {
    OperationalMode.NORMAL: set(Capability),  # Everything
    OperationalMode.DEGRADED: {
        Capability.PROCESS_EMAILS,
        Capability.PROCESS_PAYMENTS,
        Capability.CREATE_INVOICES,
        Capability.SEND_INVOICES,
        Capability.APPROVAL_PROCESSING,
        Capability.HEALTH_CHECKS,
        Capability.READ_VAULT,
        Capability.WRITE_VAULT,
        # Disabled: ODOO_SYNC, SOCIAL_MEDIA, SUBSCRIPTION_BILLING, AUDIT_REPORTS
    },
    OperationalMode.SAFE_MODE: {
        Capability.HEALTH_CHECKS,
        Capability.APPROVAL_PROCESSING,
        Capability.READ_VAULT,
        Capability.WRITE_VAULT,
        # Disabled: all business ops
    },
    OperationalMode.PAUSED: {
        Capability.HEALTH_CHECKS,
        Capability.READ_VAULT,
        # Disabled: everything except health and read
    },
    OperationalMode.RECOVERY: {
        Capability.HEALTH_CHECKS,
        Capability.READ_VAULT,
        Capability.WRITE_VAULT,
        Capability.AUDIT_REPORTS,
        # Disabled: business ops; audit reports allowed for verification
    },
}


@dataclass
class ModeTransitionRecord:
    from_mode: OperationalMode
    to_mode: OperationalMode
    reason: str
    triggered_by: str  # "system", "user", "watchdog", "escalation"
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        return {
            "from_mode": self.from_mode.value,
            "to_mode": self.to_mode.value,
            "reason": self.reason,
            "triggered_by": self.triggered_by,
            "timestamp": self.timestamp.isoformat(),
        }


class OperationalModeManager:
    """Manages the system-wide operational mode.

    Responsibilities:
    - Enforce valid state transitions
    - Gate operations behind capability checks
    - Trigger transition callbacks (watchdog, governance, etc.)
    - Persist mode history for audit trail
    - Support auto-degradation from watchdog health signals
    """

    def __init__(
        self,
        vault_path: Optional[Path] = None,
        initial_mode: OperationalMode = OperationalMode.NORMAL,
    ):
        self._mode = initial_mode
        self._vault_path = vault_path
        self._lock = threading.Lock()
        self._history: list[ModeTransitionRecord] = []
        self._callbacks: dict[OperationalMode, list[Callable]] = {}
        self._started_at = datetime.now()

    # ── Properties ───────────────────────────────────────

    @property
    def current_mode(self) -> OperationalMode:
        with self._lock:
            return self._mode

    @property
    def capabilities(self) -> set[Capability]:
        """Currently enabled capabilities."""
        return MODE_CAPABILITIES.get(self.current_mode, set())

    # ── Transition logic ─────────────────────────────────

    def transition_to(
        self,
        target: OperationalMode,
        reason: str,
        triggered_by: str = "system",
    ) -> ModeTransitionRecord:
        """Transition to a new mode.

        Raises ModeTransitionError if transition is invalid.
        """
        with self._lock:
            if target == self._mode:
                raise ModeTransitionError(f"Already in {self._mode.value} mode")

            allowed = VALID_TRANSITIONS.get(self._mode, [])
            if target not in allowed:
                raise ModeTransitionError(
                    f"Cannot transition from {self._mode.value} to {target.value}. "
                    f"Allowed: {[m.value for m in allowed]}"
                )

            record = ModeTransitionRecord(
                from_mode=self._mode,
                to_mode=target,
                reason=reason,
                triggered_by=triggered_by,
            )

            old_mode = self._mode
            self._mode = target
            self._history.append(record)

        logger.warning(
            f"Mode transition: {old_mode.value} -> {target.value} "
            f"(reason: {reason}, by: {triggered_by})"
        )

        # Fire callbacks outside lock
        self._fire_callbacks(target, record)

        # Persist
        if self._vault_path:
            self._persist_transition(record)

        return record

    # ── Capability gate ──────────────────────────────────

    def is_capable(self, capability: Capability) -> bool:
        """Check if a capability is currently enabled."""
        return capability in self.capabilities

    def require_capability(self, capability: Capability) -> None:
        """Raise if capability is not available in current mode.

        Use at the top of service methods to enforce mode restrictions.
        """
        if not self.is_capable(capability):
            raise ModeTransitionError(
                f"Capability '{capability.value}' is disabled in "
                f"{self.current_mode.value} mode"
            )

    # ── Auto-degradation signals ─────────────────────────

    def signal_degradation(self, reason: str) -> Optional[ModeTransitionRecord]:
        """Called by watchdog when health degrades.

        Automatically moves NORMAL -> DEGRADED, or DEGRADED -> SAFE_MODE.
        """
        mode = self.current_mode
        if mode == OperationalMode.NORMAL:
            return self.transition_to(
                OperationalMode.DEGRADED, reason, triggered_by="watchdog"
            )
        elif mode == OperationalMode.DEGRADED:
            return self.transition_to(
                OperationalMode.SAFE_MODE, reason, triggered_by="watchdog"
            )
        return None

    def signal_recovery(self, reason: str = "Health restored") -> Optional[ModeTransitionRecord]:
        """Called by watchdog when health improves.

        Moves RECOVERY -> NORMAL, or SAFE_MODE -> RECOVERY.
        """
        mode = self.current_mode
        if mode == OperationalMode.SAFE_MODE:
            return self.transition_to(
                OperationalMode.RECOVERY, reason, triggered_by="watchdog"
            )
        elif mode == OperationalMode.RECOVERY:
            return self.transition_to(
                OperationalMode.NORMAL, reason, triggered_by="watchdog"
            )
        return None

    def emergency_stop(self, reason: str) -> ModeTransitionRecord:
        """Force transition to PAUSED regardless of current state.

        Bypasses normal transition rules for emergency situations.
        """
        with self._lock:
            record = ModeTransitionRecord(
                from_mode=self._mode,
                to_mode=OperationalMode.PAUSED,
                reason=f"EMERGENCY: {reason}",
                triggered_by="emergency",
            )
            self._mode = OperationalMode.PAUSED
            self._history.append(record)

        logger.critical(f"EMERGENCY STOP: {reason}")

        self._fire_callbacks(OperationalMode.PAUSED, record)
        if self._vault_path:
            self._persist_transition(record)

        return record

    # ── Callbacks ────────────────────────────────────────

    def on_enter(self, mode: OperationalMode, callback: Callable) -> None:
        """Register a callback for when the system enters a specific mode.

        Signature: ``callback(record: ModeTransitionRecord) -> None``
        """
        self._callbacks.setdefault(mode, []).append(callback)

    def _fire_callbacks(self, mode: OperationalMode, record: ModeTransitionRecord) -> None:
        for cb in self._callbacks.get(mode, []):
            try:
                cb(record)
            except Exception as e:
                logger.error(f"Mode callback failed for {mode.value}: {e}")

    # ── Status / reporting ───────────────────────────────

    def get_status(self) -> dict:
        mode = self.current_mode
        return {
            "mode": mode.value,
            "capabilities": sorted(c.value for c in self.capabilities),
            "disabled": sorted(
                c.value for c in Capability if c not in self.capabilities
            ),
            "uptime_seconds": (datetime.now() - self._started_at).total_seconds(),
            "transition_count": len(self._history),
        }

    def get_history(self, limit: int = 20) -> list[dict]:
        return [r.to_dict() for r in self._history[-limit:]]

    # ── Persistence ──────────────────────────────────────

    def _persist_transition(self, record: ModeTransitionRecord) -> None:
        audit_dir = self._vault_path / "audit_logs" / "critical"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        path = audit_dir / f"mode-transitions-{today}.jsonl"
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record.to_dict()) + "\n")
