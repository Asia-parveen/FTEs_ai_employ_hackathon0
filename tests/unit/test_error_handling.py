"""Unit tests for Error Handling, Retry, Circuit Breaker, and Escalation."""

import time
import pytest
from unittest.mock import MagicMock

from src.resilience.error_handler import (
    ErrorClassifier,
    ErrorCategory,
    ErrorSeverity,
    ClassifiedError,
)
from src.resilience.retry_policy import RetryPolicy, RetryConfig, RetryResult
from src.resilience.circuit_breaker import (
    CircuitBreaker,
    CircuitBreakerConfig,
    CircuitState,
    CircuitOpenError,
    CircuitBreakerRegistry,
)
from src.resilience.escalation import (
    EscalationManager,
    EscalationLevel,
    EscalationRule,
)


# ── ErrorClassifier Tests ────────────────────────────────


class TestErrorClassifier:
    def test_classifies_connection_error_as_transient(self):
        clf = ErrorClassifier()
        err = clf.classify(ConnectionError("connection refused"))
        assert err.category == ErrorCategory.TRANSIENT
        assert err.severity == ErrorSeverity.LOW
        assert err.retryable is True

    def test_classifies_timeout_as_transient(self):
        clf = ErrorClassifier()
        err = clf.classify(TimeoutError("read timed out"))
        assert err.category == ErrorCategory.TRANSIENT
        assert err.retryable is True

    def test_classifies_value_error_as_validation(self):
        clf = ErrorClassifier()
        err = clf.classify(ValueError("invalid amount"))
        assert err.category == ErrorCategory.VALIDATION
        assert err.retryable is False

    def test_classifies_permission_error_as_authorization(self):
        clf = ErrorClassifier()
        err = clf.classify(PermissionError("access denied"))
        assert err.category == ErrorCategory.AUTHORIZATION
        assert err.severity == ErrorSeverity.HIGH

    def test_classifies_memory_error_as_critical(self):
        clf = ErrorClassifier()
        err = clf.classify(MemoryError())
        assert err.category == ErrorCategory.INFRASTRUCTURE
        assert err.severity == ErrorSeverity.CRITICAL
        assert err.retryable is False

    def test_classifies_rate_limit_by_message(self):
        clf = ErrorClassifier()
        err = clf.classify(Exception("rate limit exceeded"))
        assert err.category == ErrorCategory.TRANSIENT
        assert err.severity == ErrorSeverity.MEDIUM

    def test_unknown_error_falls_back_to_internal(self):
        clf = ErrorClassifier()

        class CustomError(Exception):
            pass

        err = clf.classify(CustomError("something weird"))
        assert err.category == ErrorCategory.INTERNAL
        assert err.severity == ErrorSeverity.MEDIUM

    def test_custom_rule_takes_precedence(self):
        clf = ErrorClassifier()
        clf.add_rule("RuntimeError", "custom", ErrorCategory.FINANCIAL, ErrorSeverity.HIGH, False)
        err = clf.classify(RuntimeError("custom problem"))
        assert err.category == ErrorCategory.FINANCIAL

    def test_tracks_error_counts(self):
        clf = ErrorClassifier()
        clf.classify(ConnectionError("a"))
        clf.classify(ConnectionError("b"))
        clf.classify(ValueError("c"))
        counts = clf.get_error_counts()
        assert counts["transient"] == 2
        assert counts["validation"] == 1

    def test_persists_to_vault(self, tmp_path):
        clf = ErrorClassifier(vault_path=tmp_path)
        (tmp_path / "audit_logs" / "daily").mkdir(parents=True)
        clf.classify(ValueError("test"))
        log_files = list((tmp_path / "audit_logs" / "daily").glob("errors-*.jsonl"))
        assert len(log_files) == 1


# ── RetryPolicy Tests ────────────────────────────────────


class TestRetryPolicy:
    def test_succeeds_on_first_attempt(self):
        policy = RetryPolicy(config=RetryConfig(max_attempts=3, base_delay_seconds=0.01))
        result = policy.execute(lambda: 42)
        assert result.success is True
        assert result.result == 42
        assert result.attempts == 1

    def test_retries_on_transient_error(self):
        call_count = 0

        def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("temporary")
            return "ok"

        policy = RetryPolicy(config=RetryConfig(max_attempts=5, base_delay_seconds=0.01))
        result = policy.execute(flaky)
        assert result.success is True
        assert result.attempts == 3
        assert len(result.errors) == 2

    def test_gives_up_on_non_retryable(self):
        def always_fails():
            raise ValueError("bad input")

        policy = RetryPolicy(config=RetryConfig(max_attempts=5, base_delay_seconds=0.01))
        result = policy.execute(always_fails)
        assert result.success is False
        assert result.attempts == 1  # No retry for non-retryable

    def test_exhausts_max_attempts(self):
        def always_fails():
            raise ConnectionError("down")

        policy = RetryPolicy(config=RetryConfig(max_attempts=3, base_delay_seconds=0.01))
        result = policy.execute(always_fails)
        assert result.success is False
        assert result.attempts == 3

    def test_per_category_override(self):
        def always_fails():
            raise ConnectionError("down")

        cfg = RetryConfig(max_attempts=5, base_delay_seconds=0.01, category_overrides={"transient": 2})
        policy = RetryPolicy(config=cfg)
        result = policy.execute(always_fails)
        assert result.attempts == 2

    def test_result_tracks_total_delay(self):
        call_count = 0

        def flaky():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise ConnectionError("temp")
            return "ok"

        policy = RetryPolicy(config=RetryConfig(max_attempts=3, base_delay_seconds=0.01, jitter=False))
        result = policy.execute(flaky)
        assert result.total_delay_seconds > 0


# ── CircuitBreaker Tests ─────────────────────────────────


class TestCircuitBreaker:
    def test_starts_closed(self):
        cb = CircuitBreaker("test")
        assert cb.state == CircuitState.CLOSED

    def test_passes_through_when_closed(self):
        cb = CircuitBreaker("test")
        result = cb.call(lambda: "ok")
        assert result == "ok"

    def test_opens_after_threshold_failures(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=3))
        for _ in range(3):
            with pytest.raises(ValueError):
                cb.call(self._fail)
        assert cb.state == CircuitState.OPEN

    def test_rejects_calls_when_open(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=2, reset_timeout_seconds=60))
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(self._fail)
        with pytest.raises(CircuitOpenError):
            cb.call(lambda: "nope")

    def test_transitions_to_half_open(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=2, reset_timeout_seconds=0.05))
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(self._fail)
        assert cb.state == CircuitState.OPEN
        time.sleep(0.1)
        assert cb.state == CircuitState.HALF_OPEN

    def test_closes_on_success_in_half_open(self):
        cb = CircuitBreaker(
            "test",
            CircuitBreakerConfig(failure_threshold=2, reset_timeout_seconds=0.05, success_threshold=1),
        )
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(self._fail)
        time.sleep(0.1)
        result = cb.call(lambda: "recovered")
        assert result == "recovered"
        assert cb.state == CircuitState.CLOSED

    def test_reopens_on_failure_in_half_open(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=2, reset_timeout_seconds=0.05))
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(self._fail)
        time.sleep(0.1)
        with pytest.raises(ValueError):
            cb.call(self._fail)
        assert cb.state == CircuitState.OPEN

    def test_manual_reset(self):
        cb = CircuitBreaker("test", CircuitBreakerConfig(failure_threshold=2))
        for _ in range(2):
            with pytest.raises(ValueError):
                cb.call(self._fail)
        assert cb.state == CircuitState.OPEN
        cb.reset()
        assert cb.state == CircuitState.CLOSED

    def test_stats_tracking(self):
        cb = CircuitBreaker("test")
        cb.call(lambda: "ok")
        stats = cb.stats
        assert stats.total_calls == 1
        assert stats.total_successes == 1

    def test_registry(self):
        reg = CircuitBreakerRegistry()
        cb1 = reg.get_or_create("service_a")
        cb2 = reg.get_or_create("service_a")
        assert cb1 is cb2
        all_stats = reg.get_all_stats()
        assert "service_a" in all_stats

    @staticmethod
    def _fail():
        raise ValueError("service down")


# ── EscalationManager Tests ──────────────────────────────


class TestEscalationManager:
    def test_critical_triggers_emergency(self):
        mgr = EscalationManager()
        clf = ErrorClassifier()
        err = clf.classify(MemoryError())
        event = mgr.escalate(err)
        assert event.level == EscalationLevel.EMERGENCY

    def test_financial_high_notifies_ceo(self):
        from src.resilience.error_handler import ErrorCategory, ErrorSeverity

        mgr = EscalationManager()
        err = ClassifiedError(
            original=Exception("payment failed"),
            category=ErrorCategory.FINANCIAL,
            severity=ErrorSeverity.HIGH,
            retryable=False,
            message="payment failed",
            error_type="PaymentError",
        )
        event = mgr.escalate(err)
        assert event.level == EscalationLevel.NOTIFY_CEO

    def test_low_severity_auto_resolves(self):
        mgr = EscalationManager()
        clf = ErrorClassifier()
        err = clf.classify(ConnectionError("temp"))
        event = mgr.escalate(err)
        assert event.level == EscalationLevel.AUTO_RESOLVE

    def test_cooldown_suppresses_duplicate(self):
        mgr = EscalationManager()
        clf = ErrorClassifier()
        err1 = clf.classify(ConnectionError("a"))
        err2 = clf.classify(ConnectionError("b"))
        event1 = mgr.escalate(err1)
        event2 = mgr.escalate(err2)
        assert event1.resolved is False
        assert event2.resolved is True  # Suppressed by cooldown
        assert event2.resolution_notes == "suppressed_by_cooldown"

    def test_callback_fires(self):
        mgr = EscalationManager()
        events_received = []
        mgr.on_escalation(EscalationLevel.EMERGENCY, lambda e: events_received.append(e))

        clf = ErrorClassifier()
        err = clf.classify(MemoryError())
        mgr.escalate(err)
        assert len(events_received) == 1

    def test_persists_to_vault(self, tmp_path):
        (tmp_path / "audit_logs" / "daily").mkdir(parents=True)
        mgr = EscalationManager(vault_path=tmp_path)
        clf = ErrorClassifier()
        err = clf.classify(MemoryError())
        mgr.escalate(err)
        log_files = list((tmp_path / "audit_logs" / "daily").glob("escalations-*.jsonl"))
        assert len(log_files) == 1

    def test_get_unresolved_count(self):
        mgr = EscalationManager()
        clf = ErrorClassifier()
        err = clf.classify(MemoryError())
        mgr.escalate(err)
        counts = mgr.get_unresolved_count()
        assert counts.get("emergency", 0) >= 1
