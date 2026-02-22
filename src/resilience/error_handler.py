"""Error Classification & Handling - TASK-016a

Classifies errors by category and severity to drive retry/escalation decisions.
Integrates with financial governance for monetary error handling.
"""

import json
import logging
import traceback
from datetime import datetime, date
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class ErrorCategory(Enum):
    """Classification categories for system errors."""
    TRANSIENT = "transient"          # Temporary failures (network timeout, rate limit)
    INFRASTRUCTURE = "infrastructure"  # System-level (disk full, OOM, service down)
    VALIDATION = "validation"        # Bad data / schema violation
    AUTHORIZATION = "authorization"  # Permission / auth failures
    FINANCIAL = "financial"          # Monetary operation failures
    EXTERNAL_API = "external_api"    # Third-party API errors (Odoo, payment gateway)
    INTERNAL = "internal"            # Application bugs
    CONFIGURATION = "configuration"  # Missing or invalid config
    DATA_INTEGRITY = "data_integrity"  # Corrupt or inconsistent data


class ErrorSeverity(Enum):
    """Severity levels driving escalation behaviour."""
    LOW = "low"           # Informational; auto-retry is fine
    MEDIUM = "medium"     # Warrants logging; may need human review later
    HIGH = "high"         # Immediate attention; halt related operations
    CRITICAL = "critical"  # System-wide impact; trigger safe mode


# Classification rules: (exception_type_name, message_pattern) -> (category, severity, retryable)
_CLASSIFICATION_RULES: list[tuple[str | None, str | None, ErrorCategory, ErrorSeverity, bool]] = [
    # Network / transient
    ("ConnectionError", None, ErrorCategory.TRANSIENT, ErrorSeverity.LOW, True),
    ("TimeoutError", None, ErrorCategory.TRANSIENT, ErrorSeverity.LOW, True),
    ("ConnectError", None, ErrorCategory.TRANSIENT, ErrorSeverity.LOW, True),
    (None, "rate limit", ErrorCategory.TRANSIENT, ErrorSeverity.MEDIUM, True),
    (None, "429", ErrorCategory.TRANSIENT, ErrorSeverity.MEDIUM, True),
    (None, "503", ErrorCategory.TRANSIENT, ErrorSeverity.MEDIUM, True),
    (None, "502", ErrorCategory.TRANSIENT, ErrorSeverity.LOW, True),
    # Odoo
    ("OdooConnectionError", None, ErrorCategory.EXTERNAL_API, ErrorSeverity.HIGH, True),
    ("OdooError", None, ErrorCategory.EXTERNAL_API, ErrorSeverity.MEDIUM, True),
    # Payment gateway
    ("PaymentGatewayError", None, ErrorCategory.FINANCIAL, ErrorSeverity.HIGH, False),
    # Validation
    ("ValidationError", None, ErrorCategory.VALIDATION, ErrorSeverity.LOW, False),
    ("ValueError", None, ErrorCategory.VALIDATION, ErrorSeverity.LOW, False),
    ("InvalidTransitionError", None, ErrorCategory.VALIDATION, ErrorSeverity.MEDIUM, False),
    # Auth
    ("PermissionError", None, ErrorCategory.AUTHORIZATION, ErrorSeverity.HIGH, False),
    (None, "authentication failed", ErrorCategory.AUTHORIZATION, ErrorSeverity.HIGH, False),
    (None, "unauthorized", ErrorCategory.AUTHORIZATION, ErrorSeverity.HIGH, False),
    # Infrastructure
    ("OSError", None, ErrorCategory.INFRASTRUCTURE, ErrorSeverity.HIGH, True),
    ("MemoryError", None, ErrorCategory.INFRASTRUCTURE, ErrorSeverity.CRITICAL, False),
    ("DiskFull", None, ErrorCategory.INFRASTRUCTURE, ErrorSeverity.CRITICAL, False),
    (None, "disk", ErrorCategory.INFRASTRUCTURE, ErrorSeverity.HIGH, True),
    # Data integrity
    ("JSONDecodeError", None, ErrorCategory.DATA_INTEGRITY, ErrorSeverity.MEDIUM, False),
    ("KeyError", None, ErrorCategory.DATA_INTEGRITY, ErrorSeverity.MEDIUM, False),
    # Governance
    ("GovernanceViolation", None, ErrorCategory.FINANCIAL, ErrorSeverity.HIGH, False),
]


@dataclass
class ClassifiedError:
    """An error enriched with classification metadata."""
    original: Exception
    category: ErrorCategory
    severity: ErrorSeverity
    retryable: bool
    message: str
    error_type: str
    timestamp: datetime = field(default_factory=datetime.now)
    context: dict = field(default_factory=dict)
    stack_trace: str = ""

    def to_dict(self) -> dict:
        return {
            "error_type": self.error_type,
            "category": self.category.value,
            "severity": self.severity.value,
            "retryable": self.retryable,
            "message": self.message,
            "timestamp": self.timestamp.isoformat(),
            "context": self.context,
            "stack_trace": self.stack_trace,
        }


class ErrorClassifier:
    """Classifies exceptions into categories/severities for routing.

    Used by RetryPolicy to decide whether to retry, by CircuitBreaker to
    decide whether to open, and by EscalationManager to decide whom to notify.
    """

    def __init__(self, vault_path: Optional[Path] = None):
        self._vault_path = vault_path
        self._error_counts: dict[str, int] = {}
        self._custom_rules: list[tuple[str | None, str | None, ErrorCategory, ErrorSeverity, bool]] = []

    def add_rule(
        self,
        type_name: str | None,
        message_pattern: str | None,
        category: ErrorCategory,
        severity: ErrorSeverity,
        retryable: bool,
    ) -> None:
        """Register a custom classification rule (checked before defaults)."""
        self._custom_rules.append((type_name, message_pattern, category, severity, retryable))

    def classify(self, error: Exception, context: dict | None = None) -> ClassifiedError:
        """Classify an exception.

        Matches against custom rules first, then built-in rules.
        Falls back to INTERNAL / MEDIUM if no rule matches.
        """
        error_type = type(error).__name__
        error_msg = str(error).lower()

        # Try custom rules first, then default rules
        for type_name, pattern, category, severity, retryable in self._custom_rules + _CLASSIFICATION_RULES:
            type_match = type_name is None or error_type == type_name
            pattern_match = pattern is None or pattern.lower() in error_msg
            if type_match and pattern_match:
                classified = ClassifiedError(
                    original=error,
                    category=category,
                    severity=severity,
                    retryable=retryable,
                    message=str(error),
                    error_type=error_type,
                    context=context or {},
                    stack_trace=traceback.format_exc(),
                )
                self._record(classified)
                return classified

        # Fallback: unrecognised error
        classified = ClassifiedError(
            original=error,
            category=ErrorCategory.INTERNAL,
            severity=ErrorSeverity.MEDIUM,
            retryable=False,
            message=str(error),
            error_type=error_type,
            context=context or {},
            stack_trace=traceback.format_exc(),
        )
        self._record(classified)
        return classified

    # ── Reporting ────────────────────────────────────────

    def get_error_counts(self) -> dict[str, int]:
        """Return cumulative counts keyed by category."""
        return dict(self._error_counts)

    def reset_counts(self) -> None:
        self._error_counts.clear()

    # ── Internal ─────────────────────────────────────────

    def _record(self, ce: ClassifiedError) -> None:
        key = ce.category.value
        self._error_counts[key] = self._error_counts.get(key, 0) + 1

        log_fn = {
            ErrorSeverity.LOW: logger.info,
            ErrorSeverity.MEDIUM: logger.warning,
            ErrorSeverity.HIGH: logger.error,
            ErrorSeverity.CRITICAL: logger.critical,
        }.get(ce.severity, logger.error)
        log_fn(
            f"[{ce.category.value}/{ce.severity.value}] {ce.error_type}: {ce.message}"
        )

        if self._vault_path:
            self._persist(ce)

    def _persist(self, ce: ClassifiedError) -> None:
        """Append error to daily audit log in vault."""
        audit_dir = self._vault_path / "audit_logs" / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        audit_file = audit_dir / f"errors-{today}.jsonl"
        with open(audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(ce.to_dict()) + "\n")
