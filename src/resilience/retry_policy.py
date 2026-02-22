"""Retry Policy with Exponential Backoff - TASK-016b

Configurable retry engine supporting:
- Exponential backoff with jitter
- Per-category retry budgets
- Integration with ErrorClassifier for retry/no-retry decisions
"""

import asyncio
import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Optional, TypeVar, Awaitable

from src.resilience.error_handler import ErrorClassifier, ClassifiedError, ErrorCategory

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass
class RetryConfig:
    """Configuration for retry behaviour."""
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    max_delay_seconds: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True  # Adds randomness to prevent thundering herd
    # Per-category overrides: category -> max_attempts
    category_overrides: dict[str, int] = field(default_factory=dict)


@dataclass
class RetryResult:
    """Result of a retried operation."""
    success: bool
    result: Any = None
    attempts: int = 0
    total_delay_seconds: float = 0.0
    errors: list[ClassifiedError] = field(default_factory=list)
    final_error: Optional[ClassifiedError] = None

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "attempts": self.attempts,
            "total_delay_seconds": round(self.total_delay_seconds, 3),
            "error_count": len(self.errors),
            "final_error": self.final_error.to_dict() if self.final_error else None,
        }


class RetryPolicy:
    """Executes operations with configurable retry logic.

    Integrates with ErrorClassifier to decide whether a given error is
    retryable before burning a retry attempt.
    """

    def __init__(
        self,
        classifier: Optional[ErrorClassifier] = None,
        config: Optional[RetryConfig] = None,
    ):
        self.classifier = classifier or ErrorClassifier()
        self.config = config or RetryConfig()

    def _calculate_delay(self, attempt: int) -> float:
        """Exponential backoff with optional jitter."""
        delay = self.config.base_delay_seconds * (
            self.config.exponential_base ** attempt
        )
        delay = min(delay, self.config.max_delay_seconds)
        if self.config.jitter:
            delay = delay * (0.5 + random.random())  # 50-150 % of calculated delay
        return delay

    def _max_attempts_for(self, category: ErrorCategory) -> int:
        """Return max attempts, respecting per-category overrides."""
        return self.config.category_overrides.get(
            category.value, self.config.max_attempts
        )

    # ── Synchronous retry ────────────────────────────────

    def execute(
        self,
        func: Callable[..., T],
        *args: Any,
        context: dict | None = None,
        **kwargs: Any,
    ) -> RetryResult:
        """Execute *func* with retries (synchronous version).

        Returns RetryResult regardless of success or failure.
        """
        ctx = context or {}
        result = RetryResult(success=False)

        for attempt in range(self.config.max_attempts):
            result.attempts = attempt + 1
            try:
                value = func(*args, **kwargs)
                result.success = True
                result.result = value
                if attempt > 0:
                    logger.info(f"Operation succeeded on attempt {attempt + 1}")
                return result
            except Exception as exc:
                classified = self.classifier.classify(exc, ctx)
                result.errors.append(classified)
                result.final_error = classified

                max_for_cat = self._max_attempts_for(classified.category)
                remaining = max_for_cat - (attempt + 1)

                if not classified.retryable or remaining <= 0:
                    logger.warning(
                        f"Non-retryable error or budget exhausted after "
                        f"{attempt + 1} attempts: {classified.message}"
                    )
                    return result

                delay = self._calculate_delay(attempt)
                result.total_delay_seconds += delay
                logger.info(
                    f"Retrying in {delay:.1f}s (attempt {attempt + 1}/{max_for_cat}) "
                    f"[{classified.category.value}]: {classified.message}"
                )
                time.sleep(delay)

        return result

    # ── Asynchronous retry ───────────────────────────────

    async def execute_async(
        self,
        func: Callable[..., Awaitable[T]],
        *args: Any,
        context: dict | None = None,
        **kwargs: Any,
    ) -> RetryResult:
        """Execute an async callable with retries."""
        ctx = context or {}
        result = RetryResult(success=False)

        for attempt in range(self.config.max_attempts):
            result.attempts = attempt + 1
            try:
                value = await func(*args, **kwargs)
                result.success = True
                result.result = value
                return result
            except Exception as exc:
                classified = self.classifier.classify(exc, ctx)
                result.errors.append(classified)
                result.final_error = classified

                max_for_cat = self._max_attempts_for(classified.category)
                remaining = max_for_cat - (attempt + 1)

                if not classified.retryable or remaining <= 0:
                    return result

                delay = self._calculate_delay(attempt)
                result.total_delay_seconds += delay
                logger.info(
                    f"Async retrying in {delay:.1f}s (attempt {attempt + 1}/{max_for_cat})"
                )
                await asyncio.sleep(delay)

        return result
