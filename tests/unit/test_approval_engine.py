"""Unit tests for the Approval Engine."""

import json
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from src.approval.approval_engine import (
    ApprovalEngine,
    ApprovalChain,
    ApprovalStep,
    ApprovalPriority,
    ApprovalOutcome,
    ApprovalRequest,
    CHAINS,
)


@pytest.fixture
def vault(tmp_path):
    (tmp_path / "governance" / "approvals" / "pending").mkdir(parents=True)
    (tmp_path / "governance" / "approvals" / "approved").mkdir(parents=True)
    (tmp_path / "governance" / "approvals" / "rejected").mkdir(parents=True)
    (tmp_path / "governance" / "approvals" / "expired").mkdir(parents=True)
    (tmp_path / "audit_logs" / "daily").mkdir(parents=True)
    return tmp_path


@pytest.fixture
def engine(vault):
    return ApprovalEngine(vault_path=vault)


def _create_std_request(engine: ApprovalEngine, chain="financial_low", **kw) -> ApprovalRequest:
    defaults = dict(
        chain_name=chain,
        subject="Test request",
        description="Test",
        requestor="agent",
        entity_type="invoice",
        entity_id="INV-001",
        financial_impact=Decimal("1000"),
    )
    defaults.update(kw)
    return engine.create_request(**defaults)


# ── Request creation ─────────────────────────────────────


class TestRequestCreation:
    def test_creates_with_id(self, engine):
        req = _create_std_request(engine)
        assert req.request_id.startswith("APRQ-")
        assert req.outcome == ApprovalOutcome.PENDING

    def test_persists_to_pending_dir(self, engine, vault):
        req = _create_std_request(engine)
        fp = vault / "governance" / "approvals" / "pending" / f"{req.request_id}.json"
        assert fp.exists()

    def test_unknown_chain_raises(self, engine):
        with pytest.raises(ValueError, match="Unknown approval chain"):
            _create_std_request(engine, chain="nonexistent")

    def test_request_created_callback(self, engine):
        events = []
        engine.on("request_created", lambda r: events.append(r))
        _create_std_request(engine)
        assert len(events) == 1


# ── Voting ───────────────────────────────────────────────


class TestVoting:
    def test_approve_single_step(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        updated = engine.vote(req.request_id, "mgr1", "manager", "approve")
        assert updated.outcome == ApprovalOutcome.APPROVED

    def test_reject_single_step(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        updated = engine.vote(req.request_id, "mgr1", "manager", "reject", "Too expensive")
        assert updated.outcome == ApprovalOutcome.REJECTED
        assert "mgr1" in updated.resolution_notes

    def test_multi_step_chain_advances(self, engine):
        req = _create_std_request(engine, chain="financial_medium")
        # Step 0: manager approves
        updated = engine.vote(req.request_id, "mgr1", "manager", "approve")
        assert updated.outcome == ApprovalOutcome.PENDING
        assert updated.current_step == 1
        # Step 1: CEO approves
        updated = engine.vote(req.request_id, "ceo1", "ceo", "approve")
        assert updated.outcome == ApprovalOutcome.APPROVED

    def test_wrong_role_raises(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        with pytest.raises(ValueError, match="Step requires"):
            engine.vote(req.request_id, "intern1", "intern", "approve")

    def test_vote_on_resolved_raises(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        with pytest.raises(ValueError, match="already approved"):
            engine.vote(req.request_id, "mgr2", "manager", "approve")

    def test_vote_not_found_raises(self, engine):
        with pytest.raises(ValueError, match="not found"):
            engine.vote("APRQ-nonexistent", "mgr1", "manager", "approve")

    def test_invalid_decision_raises(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        with pytest.raises(ValueError, match="Invalid decision"):
            engine.vote(req.request_id, "mgr1", "manager", "abstain")

    def test_step_advanced_callback(self, engine):
        events = []
        engine.on("step_advanced", lambda r: events.append(r))
        req = _create_std_request(engine, chain="financial_medium")
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        assert len(events) == 1

    def test_admin_can_vote_any_step(self, engine):
        """Admin bypasses role check but vote counts by approver_role, so admin
        vote alone doesn't meet the step threshold—need a matching-role vote too."""
        req = _create_std_request(engine, chain="financial_low")
        # Admin vote is accepted (no role error) but doesn't count as 'manager'
        updated = engine.vote(req.request_id, "admin1", "admin", "approve")
        assert updated.outcome == ApprovalOutcome.PENDING
        # Manager vote satisfies the step
        updated = engine.vote(req.request_id, "mgr1", "manager", "approve")
        assert updated.outcome == ApprovalOutcome.APPROVED


# ── Multi-approval step ──────────────────────────────────


class TestMultiApproval:
    def test_board_requires_two_approvals(self, engine):
        req = _create_std_request(engine, chain="financial_high")
        # Step 0: CEO approves → advances to step 1 (board, needs 2)
        updated = engine.vote(req.request_id, "ceo1", "ceo", "approve")
        assert updated.current_step == 1
        # Board vote 1 — still pending (re-read from file after step advance)
        updated = engine.vote(req.request_id, "board1", "board", "approve")
        assert updated.outcome == ApprovalOutcome.PENDING
        # Board vote 2 — completes
        updated = engine.vote(req.request_id, "board2", "board", "approve")
        assert updated.outcome == ApprovalOutcome.APPROVED


# ── Withdrawal ───────────────────────────────────────────


class TestWithdrawal:
    def test_withdraw_pending(self, engine):
        req = _create_std_request(engine)
        withdrawn = engine.withdraw_request(req.request_id, "Changed my mind")
        assert withdrawn.outcome == ApprovalOutcome.WITHDRAWN

    def test_withdraw_resolved_raises(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        with pytest.raises(ValueError, match="Cannot withdraw"):
            engine.withdraw_request(req.request_id)

    def test_withdraw_not_found_raises(self, engine):
        with pytest.raises(ValueError, match="not found"):
            engine.withdraw_request("APRQ-ghost")


# ── Emergency reject all ─────────────────────────────────


class TestEmergencyReject:
    def test_rejects_all_pending(self, engine):
        r1 = _create_std_request(engine, entity_id="INV-001")
        r2 = _create_std_request(engine, entity_id="INV-002")
        rejected = engine.emergency_reject_all("system shutdown")
        assert len(rejected) == 2
        for r in rejected:
            assert r.outcome == ApprovalOutcome.REJECTED
            assert "EMERGENCY" in r.resolution_notes

    def test_triggers_mode_manager_stop(self, engine):
        from unittest.mock import MagicMock

        mm = MagicMock()
        engine._mode_manager = mm
        _create_std_request(engine)
        engine.emergency_reject_all("fire")
        mm.emergency_stop.assert_called_once_with("fire")


# ── Queries ──────────────────────────────────────────────


class TestQueries:
    def test_list_pending(self, engine):
        _create_std_request(engine, entity_id="INV-A")
        _create_std_request(engine, entity_id="INV-B")
        pending = engine.list_pending()
        assert len(pending) == 2

    def test_list_pending_filtered_by_role(self, engine):
        _create_std_request(engine, chain="financial_low", entity_id="INV-A")
        _create_std_request(engine, chain="emergency", entity_id="INV-B")
        # financial_low needs "manager", emergency needs "ceo"
        manager_list = engine.list_pending(approver_role="manager")
        assert len(manager_list) == 1

    def test_get_stats(self, engine):
        _create_std_request(engine, chain="financial_low", entity_id="INV-1")
        req = _create_std_request(engine, chain="financial_low", entity_id="INV-2")
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        stats = engine.get_stats()
        assert stats["pending"] == 1
        assert stats["approved"] == 1

    def test_get_request_across_dirs(self, engine):
        req = _create_std_request(engine, chain="financial_low")
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        found = engine.get_request(req.request_id)
        assert found is not None
        assert found.outcome == ApprovalOutcome.APPROVED


# ── Serialization round-trip ─────────────────────────────


class TestSerialization:
    def test_request_roundtrip(self, engine):
        req = _create_std_request(engine, financial_impact=Decimal("9999.99"))
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        loaded = engine.get_request(req.request_id)
        assert loaded.financial_impact == Decimal("9999.99")
        assert len(loaded.votes) == 1
        assert loaded.votes[0].voter_id == "mgr1"

    def test_audit_log_written(self, engine, vault):
        req = _create_std_request(engine, chain="financial_low")
        engine.vote(req.request_id, "mgr1", "manager", "approve")
        log_files = list((vault / "audit_logs" / "daily").glob("approvals-*.jsonl"))
        assert len(log_files) == 1
