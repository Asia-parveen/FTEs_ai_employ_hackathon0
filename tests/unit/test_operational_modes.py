"""Unit tests for Operational Modes Manager."""

import pytest

from src.resilience.operational_modes import (
    OperationalModeManager,
    OperationalMode,
    Capability,
    ModeTransitionError,
    MODE_CAPABILITIES,
)


@pytest.fixture
def manager(tmp_path):
    (tmp_path / "audit_logs" / "critical").mkdir(parents=True)
    return OperationalModeManager(vault_path=tmp_path)


class TestModeTransitions:
    def test_starts_in_normal(self, manager):
        assert manager.current_mode == OperationalMode.NORMAL

    def test_normal_to_degraded(self, manager):
        record = manager.transition_to(OperationalMode.DEGRADED, "high CPU", "watchdog")
        assert manager.current_mode == OperationalMode.DEGRADED
        assert record.from_mode == OperationalMode.NORMAL
        assert record.to_mode == OperationalMode.DEGRADED
        assert record.triggered_by == "watchdog"

    def test_normal_to_safe_mode(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "critical failure")
        assert manager.current_mode == OperationalMode.SAFE_MODE

    def test_normal_to_paused(self, manager):
        manager.transition_to(OperationalMode.PAUSED, "maintenance")
        assert manager.current_mode == OperationalMode.PAUSED

    def test_degraded_to_normal(self, manager):
        manager.transition_to(OperationalMode.DEGRADED, "degraded")
        manager.transition_to(OperationalMode.NORMAL, "recovered")
        assert manager.current_mode == OperationalMode.NORMAL

    def test_safe_mode_to_recovery(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "critical")
        manager.transition_to(OperationalMode.RECOVERY, "starting recovery")
        assert manager.current_mode == OperationalMode.RECOVERY

    def test_recovery_to_normal(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "critical")
        manager.transition_to(OperationalMode.RECOVERY, "recovering")
        manager.transition_to(OperationalMode.NORMAL, "fully recovered")
        assert manager.current_mode == OperationalMode.NORMAL

    def test_invalid_transition_raises(self, manager):
        with pytest.raises(ModeTransitionError, match="Cannot transition"):
            manager.transition_to(OperationalMode.RECOVERY, "invalid")

    def test_same_mode_raises(self, manager):
        with pytest.raises(ModeTransitionError, match="Already in"):
            manager.transition_to(OperationalMode.NORMAL, "no change")

    def test_paused_to_recovery(self, manager):
        manager.transition_to(OperationalMode.PAUSED, "paused")
        manager.transition_to(OperationalMode.RECOVERY, "restarting")
        assert manager.current_mode == OperationalMode.RECOVERY

    def test_recovery_to_degraded(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "bad")
        manager.transition_to(OperationalMode.RECOVERY, "recovering")
        manager.transition_to(OperationalMode.DEGRADED, "partial recovery")
        assert manager.current_mode == OperationalMode.DEGRADED


class TestCapabilities:
    def test_normal_has_all_capabilities(self, manager):
        assert manager.capabilities == set(Capability)

    def test_degraded_disables_odoo_and_social(self, manager):
        manager.transition_to(OperationalMode.DEGRADED, "test")
        assert Capability.PROCESS_EMAILS in manager.capabilities
        assert Capability.ODOO_SYNC not in manager.capabilities
        assert Capability.SOCIAL_MEDIA not in manager.capabilities

    def test_safe_mode_minimal(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "test")
        assert Capability.HEALTH_CHECKS in manager.capabilities
        assert Capability.READ_VAULT in manager.capabilities
        assert Capability.PROCESS_PAYMENTS not in manager.capabilities
        assert Capability.CREATE_INVOICES not in manager.capabilities

    def test_paused_read_only(self, manager):
        manager.transition_to(OperationalMode.PAUSED, "test")
        assert Capability.READ_VAULT in manager.capabilities
        assert Capability.WRITE_VAULT not in manager.capabilities
        assert Capability.PROCESS_EMAILS not in manager.capabilities

    def test_recovery_allows_audit(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "test")
        manager.transition_to(OperationalMode.RECOVERY, "test")
        assert Capability.AUDIT_REPORTS in manager.capabilities
        assert Capability.PROCESS_PAYMENTS not in manager.capabilities

    def test_is_capable(self, manager):
        assert manager.is_capable(Capability.PROCESS_PAYMENTS) is True
        manager.transition_to(OperationalMode.PAUSED, "test")
        assert manager.is_capable(Capability.PROCESS_PAYMENTS) is False

    def test_require_capability_raises_when_disabled(self, manager):
        manager.transition_to(OperationalMode.PAUSED, "test")
        with pytest.raises(ModeTransitionError, match="disabled"):
            manager.require_capability(Capability.PROCESS_PAYMENTS)


class TestAutoDegradation:
    def test_signal_degradation_normal_to_degraded(self, manager):
        record = manager.signal_degradation("high memory usage")
        assert manager.current_mode == OperationalMode.DEGRADED
        assert record.triggered_by == "watchdog"

    def test_signal_degradation_degraded_to_safe(self, manager):
        manager.transition_to(OperationalMode.DEGRADED, "test")
        record = manager.signal_degradation("disk full")
        assert manager.current_mode == OperationalMode.SAFE_MODE

    def test_signal_degradation_in_safe_returns_none(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "test")
        result = manager.signal_degradation("more problems")
        assert result is None

    def test_signal_recovery_safe_to_recovery(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "test")
        record = manager.signal_recovery()
        assert manager.current_mode == OperationalMode.RECOVERY

    def test_signal_recovery_recovery_to_normal(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "test")
        manager.transition_to(OperationalMode.RECOVERY, "test")
        manager.signal_recovery()
        assert manager.current_mode == OperationalMode.NORMAL


class TestEmergencyStop:
    def test_emergency_from_normal(self, manager):
        record = manager.emergency_stop("critical failure")
        assert manager.current_mode == OperationalMode.PAUSED
        assert "EMERGENCY" in record.reason

    def test_emergency_from_degraded(self, manager):
        manager.transition_to(OperationalMode.DEGRADED, "test")
        manager.emergency_stop("database corrupted")
        assert manager.current_mode == OperationalMode.PAUSED

    def test_emergency_from_recovery(self, manager):
        manager.transition_to(OperationalMode.SAFE_MODE, "test")
        manager.transition_to(OperationalMode.RECOVERY, "test")
        manager.emergency_stop("recovery failed")
        assert manager.current_mode == OperationalMode.PAUSED


class TestCallbacksAndStatus:
    def test_on_enter_callback_fires(self, manager):
        events = []
        manager.on_enter(OperationalMode.DEGRADED, lambda r: events.append(r))
        manager.transition_to(OperationalMode.DEGRADED, "test")
        assert len(events) == 1
        assert events[0].to_mode == OperationalMode.DEGRADED

    def test_get_status(self, manager):
        status = manager.get_status()
        assert status["mode"] == "normal"
        assert "capabilities" in status
        assert status["transition_count"] == 0

    def test_get_history(self, manager):
        manager.transition_to(OperationalMode.DEGRADED, "step1")
        manager.transition_to(OperationalMode.NORMAL, "step2")
        history = manager.get_history()
        assert len(history) == 2
        assert history[0]["from_mode"] == "normal"
        assert history[1]["from_mode"] == "degraded"

    def test_persists_transitions(self, manager, tmp_path):
        manager.transition_to(OperationalMode.DEGRADED, "test")
        log_files = list((tmp_path / "audit_logs" / "critical").glob("mode-transitions-*.jsonl"))
        assert len(log_files) == 1
