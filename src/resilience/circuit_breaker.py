"""Circuit Breaker Pattern - TASK-016c

Prevents cascading failures by short-circuiting calls to unhealthy
external services (Odoo, payment gateway, etc.).

States:
  CLOSED   -> requests pass through normally
  OPEN     -> requests fail immediately (service is down)
  HALF_OPEN -> a single probe request is allowed to test recovery
"""

import logging
import time
import threading
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")


class CircuitState(Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(Exception):
    """Raised when a call is rejected because the circuit is open."""

    def __init__(self, name: str, remaining_seconds: float):
        self.name = name
        self.remaining_seconds = remaining_seconds
        super().__init__(
            f"Circuit '{name}' is OPEN. Reset in {remaining_seconds:.0f}s."
        )


@dataclass
class CircuitBreakerConfig:
    failure_threshold: int = 5        # Consecutive failures to trip
    success_threshold: int = 2        # Consecutive successes to close from half-open
    reset_timeout_seconds: float = 30.0  # Time in OPEN before moving to HALF_OPEN
    half_open_max_calls: int = 1      # Max concurrent probes in HALF_OPEN


@dataclass
class CircuitStats:
    total_calls: int = 0
    total_failures: int = 0
    total_successes: int = 0
    consecutive_failures: int = 0
    consecutive_successes: int = 0
    last_failure_time: Optional[datetime] = None
    last_success_time: Optional[datetime] = None
    times_opened: int = 0
    state: CircuitState = CircuitState.CLOSED

    def to_dict(self) -> dict:
        return {
            "total_calls": self.total_calls,
            "total_failures": self.total_failures,
            "total_successes": self.total_successes,
            "consecutive_failures": self.consecutive_failures,
            "consecutive_successes": self.consecutive_successes,
            "last_failure": self.last_failure_time.isoformat() if self.last_failure_time else None,
            "last_success": self.last_success_time.isoformat() if self.last_success_time else None,
            "times_opened": self.times_opened,
            "state": self.state.value,
        }


class CircuitBreaker:
    """Thread-safe circuit breaker for external service calls.

    Usage::

        cb = CircuitBreaker("odoo_api")

        try:
            result = cb.call(odoo_client.create_invoice, invoice_data)
        except CircuitOpenError:
            # Service is known to be down; use fallback
            ...
    """

    def __init__(self, name: str, config: Optional[CircuitBreakerConfig] = None):
        self.name = name
        self.config = config or CircuitBreakerConfig()
        self._stats = CircuitStats()
        self._lock = threading.Lock()
        self._opened_at: Optional[float] = None
        self._half_open_calls = 0

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._evaluate_state()

    @property
    def stats(self) -> CircuitStats:
        with self._lock:
            self._stats.state = self._evaluate_state()
            return self._stats

    def _evaluate_state(self) -> CircuitState:
        """Determine current state (must hold lock)."""
        if self._stats.state == CircuitState.OPEN:
            elapsed = time.time() - (self._opened_at or 0)
            if elapsed >= self.config.reset_timeout_seconds:
                self._stats.state = CircuitState.HALF_OPEN
                self._half_open_calls = 0
                logger.info(f"Circuit '{self.name}' -> HALF_OPEN (timeout elapsed)")
        return self._stats.state

    def _trip(self) -> None:
        """Open the circuit (must hold lock)."""
        self._stats.state = CircuitState.OPEN
        self._opened_at = time.time()
        self._stats.times_opened += 1
        logger.warning(
            f"Circuit '{self.name}' -> OPEN after "
            f"{self._stats.consecutive_failures} consecutive failures"
        )

    def _close(self) -> None:
        """Close the circuit (must hold lock)."""
        self._stats.state = CircuitState.CLOSED
        self._stats.consecutive_failures = 0
        self._opened_at = None
        logger.info(f"Circuit '{self.name}' -> CLOSED (recovered)")

    def _record_success(self) -> None:
        with self._lock:
            self._stats.total_calls += 1
            self._stats.total_successes += 1
            self._stats.consecutive_successes += 1
            self._stats.consecutive_failures = 0
            self._stats.last_success_time = datetime.now()

            if (
                self._stats.state == CircuitState.HALF_OPEN
                and self._stats.consecutive_successes >= self.config.success_threshold
            ):
                self._close()

    def _record_failure(self) -> None:
        with self._lock:
            self._stats.total_calls += 1
            self._stats.total_failures += 1
            self._stats.consecutive_failures += 1
            self._stats.consecutive_successes = 0
            self._stats.last_failure_time = datetime.now()

            if self._stats.state == CircuitState.HALF_OPEN:
                # Any failure in half-open immediately re-opens
                self._trip()
            elif (
                self._stats.state == CircuitState.CLOSED
                and self._stats.consecutive_failures >= self.config.failure_threshold
            ):
                self._trip()

    def _can_execute(self) -> bool:
        """Check whether a call is allowed (must hold lock)."""
        state = self._evaluate_state()
        if state == CircuitState.CLOSED:
            return True
        if state == CircuitState.HALF_OPEN:
            if self._half_open_calls < self.config.half_open_max_calls:
                self._half_open_calls += 1
                return True
            return False
        return False  # OPEN

    # ── Public API ───────────────────────────────────────

    def call(self, func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        """Execute *func* through the circuit breaker (synchronous).

        Raises CircuitOpenError if the circuit is open.
        """
        with self._lock:
            if not self._can_execute():
                remaining = self.config.reset_timeout_seconds - (
                    time.time() - (self._opened_at or 0)
                )
                raise CircuitOpenError(self.name, max(0, remaining))

        try:
            result = func(*args, **kwargs)
            self._record_success()
            return result
        except Exception:
            self._record_failure()
            raise

    async def call_async(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Execute an async callable through the circuit breaker."""
        with self._lock:
            if not self._can_execute():
                remaining = self.config.reset_timeout_seconds - (
                    time.time() - (self._opened_at or 0)
                )
                raise CircuitOpenError(self.name, max(0, remaining))

        try:
            result = await func(*args, **kwargs)
            self._record_success()
            return result
        except Exception:
            self._record_failure()
            raise

    def reset(self) -> None:
        """Manually reset the circuit to CLOSED."""
        with self._lock:
            self._close()
            self._stats.consecutive_failures = 0
            self._stats.consecutive_successes = 0


class CircuitBreakerRegistry:
    """Central registry for all circuit breakers in the system."""

    def __init__(self):
        self._breakers: dict[str, CircuitBreaker] = {}

    def get_or_create(
        self, name: str, config: Optional[CircuitBreakerConfig] = None
    ) -> CircuitBreaker:
        if name not in self._breakers:
            self._breakers[name] = CircuitBreaker(name, config)
        return self._breakers[name]

    def get_all_stats(self) -> dict[str, dict]:
        return {name: cb.stats.to_dict() for name, cb in self._breakers.items()}

    def reset_all(self) -> None:
        for cb in self._breakers.values():
            cb.reset()
