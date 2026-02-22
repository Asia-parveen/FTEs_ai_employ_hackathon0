"""Gold-Grade Approval Engine - TASK-019

Production approval system with:
- Multi-level approval chains (auto -> manager -> CEO -> board)
- Time-based expiry with automatic escalation
- Emergency shutdown capability
- Integration with Financial Governance and Operational Modes
- Vault-persisted approval records with full audit trail
"""

import json
import logging
import uuid
from datetime import datetime, date, timedelta
from decimal import Decimal
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class ApprovalPriority(Enum):
    STANDARD = "standard"
    URGENT = "urgent"
    EMERGENCY = "emergency"


class ApprovalOutcome(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    ESCALATED = "escalated"
    WITHDRAWN = "withdrawn"


@dataclass
class ApprovalStep:
    """Single step in an approval chain."""
    approver_role: str  # "auto", "manager", "ceo", "board"
    required_count: int = 1
    timeout_hours: int = 24
    auto_escalate: bool = True  # Escalate to next step on timeout


@dataclass
class ApprovalChain:
    """Ordered sequence of approval steps."""
    name: str
    steps: list[ApprovalStep]
    description: str = ""

    def get_step(self, index: int) -> Optional[ApprovalStep]:
        if 0 <= index < len(self.steps):
            return self.steps[index]
        return None


# ── Pre-defined chains ───────────────────────────────────

CHAINS: dict[str, ApprovalChain] = {
    "financial_low": ApprovalChain(
        name="financial_low",
        description="Low-value financial operations",
        steps=[
            ApprovalStep("manager", required_count=1, timeout_hours=24),
        ],
    ),
    "financial_medium": ApprovalChain(
        name="financial_medium",
        description="Medium-value financial operations",
        steps=[
            ApprovalStep("manager", required_count=1, timeout_hours=12),
            ApprovalStep("ceo", required_count=1, timeout_hours=24),
        ],
    ),
    "financial_high": ApprovalChain(
        name="financial_high",
        description="High-value financial operations",
        steps=[
            ApprovalStep("ceo", required_count=1, timeout_hours=6),
            ApprovalStep("board", required_count=2, timeout_hours=48),
        ],
    ),
    "operational": ApprovalChain(
        name="operational",
        description="Non-financial operational changes",
        steps=[
            ApprovalStep("manager", required_count=1, timeout_hours=48),
        ],
    ),
    "emergency": ApprovalChain(
        name="emergency",
        description="Emergency operations requiring immediate approval",
        steps=[
            ApprovalStep("ceo", required_count=1, timeout_hours=1, auto_escalate=False),
        ],
    ),
}


@dataclass
class ApprovalVote:
    """Individual vote on an approval request."""
    voter_id: str
    voter_role: str
    decision: str  # "approve", "reject"
    comments: str = ""
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        return {
            "voter_id": self.voter_id,
            "voter_role": self.voter_role,
            "decision": self.decision,
            "comments": self.comments,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class ApprovalRequest:
    """Complete approval request with chain tracking."""
    request_id: str
    chain_name: str
    current_step: int
    subject: str
    description: str
    requestor: str
    entity_type: str  # "invoice", "payment", "policy", "operational"
    entity_id: str
    financial_impact: Decimal = Decimal("0.00")
    priority: ApprovalPriority = ApprovalPriority.STANDARD
    outcome: ApprovalOutcome = ApprovalOutcome.PENDING
    votes: list[ApprovalVote] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    step_started_at: datetime = field(default_factory=datetime.now)
    resolved_at: Optional[datetime] = None
    resolution_notes: str = ""
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "request_id": self.request_id,
            "chain_name": self.chain_name,
            "current_step": self.current_step,
            "subject": self.subject,
            "description": self.description,
            "requestor": self.requestor,
            "entity_type": self.entity_type,
            "entity_id": self.entity_id,
            "financial_impact": str(self.financial_impact),
            "priority": self.priority.value,
            "outcome": self.outcome.value,
            "votes": [v.to_dict() for v in self.votes],
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "step_started_at": self.step_started_at.isoformat(),
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolution_notes": self.resolution_notes,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ApprovalRequest":
        votes = [
            ApprovalVote(
                voter_id=v["voter_id"],
                voter_role=v["voter_role"],
                decision=v["decision"],
                comments=v.get("comments", ""),
                timestamp=datetime.fromisoformat(v["timestamp"]),
            )
            for v in data.get("votes", [])
        ]
        return cls(
            request_id=data["request_id"],
            chain_name=data["chain_name"],
            current_step=data["current_step"],
            subject=data["subject"],
            description=data["description"],
            requestor=data["requestor"],
            entity_type=data["entity_type"],
            entity_id=data["entity_id"],
            financial_impact=Decimal(str(data.get("financial_impact", "0"))),
            priority=ApprovalPriority(data.get("priority", "standard")),
            outcome=ApprovalOutcome(data.get("outcome", "pending")),
            votes=votes,
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            step_started_at=datetime.fromisoformat(data["step_started_at"]),
            resolved_at=datetime.fromisoformat(data["resolved_at"]) if data.get("resolved_at") else None,
            resolution_notes=data.get("resolution_notes", ""),
            metadata=data.get("metadata", {}),
        )


class ApprovalEngine:
    """Gold-grade approval engine.

    Manages the full lifecycle of approval requests:
    1. Create request with appropriate chain
    2. Collect votes at each step
    3. Auto-escalate on timeout
    4. Persist state to vault
    5. Integrate with operational modes for emergency shutdown
    """

    def __init__(
        self,
        vault_path: Path,
        chains: Optional[dict[str, ApprovalChain]] = None,
        mode_manager=None,  # OperationalModeManager (optional integration)
    ):
        self.vault_path = vault_path
        self.approvals_root = vault_path / "governance" / "approvals"
        self._chains = chains or dict(CHAINS)
        self._mode_manager = mode_manager
        self._callbacks: dict[str, list[Callable]] = {}  # event -> callbacks

    # ── Request creation ─────────────────────────────────

    def create_request(
        self,
        chain_name: str,
        subject: str,
        description: str,
        requestor: str,
        entity_type: str,
        entity_id: str,
        financial_impact: Decimal = Decimal("0"),
        priority: ApprovalPriority = ApprovalPriority.STANDARD,
        metadata: dict | None = None,
    ) -> ApprovalRequest:
        """Create a new approval request.

        Raises ValueError if chain is not found.
        """
        if chain_name not in self._chains:
            raise ValueError(f"Unknown approval chain: {chain_name}")

        request = ApprovalRequest(
            request_id=f"APRQ-{uuid.uuid4().hex[:10]}",
            chain_name=chain_name,
            current_step=0,
            subject=subject,
            description=description,
            requestor=requestor,
            entity_type=entity_type,
            entity_id=entity_id,
            financial_impact=financial_impact,
            priority=priority,
            metadata=metadata or {},
        )

        self._save_request(request)
        self._fire("request_created", request)

        logger.info(
            f"Approval request {request.request_id} created: "
            f"{subject} (chain={chain_name}, impact={financial_impact})"
        )

        return request

    # ── Voting ───────────────────────────────────────────

    def vote(
        self,
        request_id: str,
        voter_id: str,
        voter_role: str,
        decision: str,
        comments: str = "",
    ) -> ApprovalRequest:
        """Cast a vote on an approval request.

        Args:
            decision: "approve" or "reject"

        Returns updated ApprovalRequest.
        Raises ValueError if request not found or already resolved.
        """
        request = self.get_request(request_id)
        if not request:
            raise ValueError(f"Approval request {request_id} not found")

        if request.outcome != ApprovalOutcome.PENDING:
            raise ValueError(
                f"Request {request_id} is already {request.outcome.value}"
            )

        chain = self._chains[request.chain_name]
        current_step = chain.get_step(request.current_step)
        if not current_step:
            raise ValueError(f"Invalid step {request.current_step} in chain {request.chain_name}")

        # Validate voter role matches current step
        if voter_role != current_step.approver_role and voter_role != "admin":
            raise ValueError(
                f"Step requires '{current_step.approver_role}' but voter is '{voter_role}'"
            )

        vote_obj = ApprovalVote(
            voter_id=voter_id,
            voter_role=voter_role,
            decision=decision,
            comments=comments,
        )
        request.votes.append(vote_obj)
        request.updated_at = datetime.now()

        if decision == "reject":
            self._resolve(request, ApprovalOutcome.REJECTED, f"Rejected by {voter_id}: {comments}")
        elif decision == "approve":
            # Count approvals for current step
            step_approvals = [
                v for v in request.votes
                if v.decision == "approve" and v.voter_role == current_step.approver_role
            ]
            if len(step_approvals) >= current_step.required_count:
                # Step passed -> advance or complete
                next_step_idx = request.current_step + 1
                if next_step_idx >= len(chain.steps):
                    self._resolve(request, ApprovalOutcome.APPROVED, "All steps approved")
                else:
                    request.current_step = next_step_idx
                    request.step_started_at = datetime.now()
                    self._save_request(request)
                    self._fire("step_advanced", request)
                    logger.info(
                        f"Request {request_id} advanced to step {next_step_idx}"
                    )
        else:
            raise ValueError(f"Invalid decision: {decision}. Must be 'approve' or 'reject'.")

        # Persist vote even if step didn't advance or resolve
        if request.outcome == ApprovalOutcome.PENDING:
            self._save_request(request)

        return request

    # ── Expiry & escalation ──────────────────────────────

    def process_expirations(self) -> list[ApprovalRequest]:
        """Check all pending requests for expiry and auto-escalate.

        Should be called periodically (e.g., every 5 minutes).
        Returns list of requests that were escalated or expired.
        """
        affected = []
        pending_dir = self.approvals_root / "pending"
        if not pending_dir.exists():
            return affected

        for fp in pending_dir.glob("*.json"):
            try:
                request = self._load_request(fp)
                if request.outcome != ApprovalOutcome.PENDING:
                    continue

                chain = self._chains.get(request.chain_name)
                if not chain:
                    continue

                step = chain.get_step(request.current_step)
                if not step:
                    continue

                elapsed = datetime.now() - request.step_started_at
                timeout = timedelta(hours=step.timeout_hours)

                if elapsed >= timeout:
                    if step.auto_escalate:
                        next_idx = request.current_step + 1
                        if next_idx < len(chain.steps):
                            # Escalate to next step
                            request.current_step = next_idx
                            request.step_started_at = datetime.now()
                            request.outcome = ApprovalOutcome.PENDING
                            request.updated_at = datetime.now()
                            request.metadata["escalation_reason"] = (
                                f"Timeout after {step.timeout_hours}h at step "
                                f"{request.current_step - 1}"
                            )
                            self._save_request(request)
                            self._fire("escalated", request)
                            logger.warning(
                                f"Request {request.request_id} escalated to step "
                                f"{next_idx} (timeout)"
                            )
                        else:
                            self._resolve(
                                request,
                                ApprovalOutcome.EXPIRED,
                                f"Expired after {step.timeout_hours}h at final step",
                            )
                    else:
                        self._resolve(
                            request,
                            ApprovalOutcome.EXPIRED,
                            f"Expired after {step.timeout_hours}h (no auto-escalate)",
                        )
                    affected.append(request)

            except (json.JSONDecodeError, KeyError, ValueError) as e:
                logger.error(f"Failed to process expiration for {fp}: {e}")

        return affected

    # ── Emergency shutdown ───────────────────────────────

    def emergency_reject_all(self, reason: str) -> list[ApprovalRequest]:
        """Reject all pending approvals. Used during emergency shutdown.

        Also triggers PAUSED mode if mode_manager is available.
        """
        rejected = []
        pending_dir = self.approvals_root / "pending"
        if not pending_dir.exists():
            return rejected

        for fp in pending_dir.glob("*.json"):
            try:
                request = self._load_request(fp)
                if request.outcome == ApprovalOutcome.PENDING:
                    self._resolve(
                        request,
                        ApprovalOutcome.REJECTED,
                        f"EMERGENCY: {reason}",
                    )
                    rejected.append(request)
            except (json.JSONDecodeError, KeyError) as e:
                logger.error(f"Failed to emergency-reject {fp}: {e}")

        if self._mode_manager:
            try:
                self._mode_manager.emergency_stop(reason)
            except Exception as e:
                logger.error(f"Failed to trigger emergency stop: {e}")

        logger.critical(f"Emergency reject all: {len(rejected)} requests rejected")
        return rejected

    # ── Withdrawal ───────────────────────────────────────

    def withdraw_request(self, request_id: str, reason: str = "") -> ApprovalRequest:
        """Withdraw a pending request (requestor cancels)."""
        request = self.get_request(request_id)
        if not request:
            raise ValueError(f"Request {request_id} not found")
        if request.outcome != ApprovalOutcome.PENDING:
            raise ValueError(f"Cannot withdraw {request.outcome.value} request")

        self._resolve(request, ApprovalOutcome.WITHDRAWN, reason or "Withdrawn by requestor")
        return request

    # ── Queries ──────────────────────────────────────────

    def get_request(self, request_id: str) -> Optional[ApprovalRequest]:
        """Find a request by ID across all status directories."""
        for outcome in ["pending", "approved", "rejected", "expired"]:
            fp = self.approvals_root / outcome / f"{request_id}.json"
            if fp.exists():
                return self._load_request(fp)
        return None

    def list_pending(self, approver_role: Optional[str] = None) -> list[ApprovalRequest]:
        """List pending requests, optionally filtered by the approver role needed."""
        pending_dir = self.approvals_root / "pending"
        if not pending_dir.exists():
            return []

        results = []
        for fp in pending_dir.glob("*.json"):
            try:
                request = self._load_request(fp)
                if request.outcome != ApprovalOutcome.PENDING:
                    continue
                if approver_role:
                    chain = self._chains.get(request.chain_name)
                    if chain:
                        step = chain.get_step(request.current_step)
                        if step and step.approver_role != approver_role:
                            continue
                results.append(request)
            except (json.JSONDecodeError, KeyError):
                continue

        return sorted(results, key=lambda r: r.created_at)

    def get_stats(self) -> dict:
        """Get approval system statistics."""
        stats = {"pending": 0, "approved": 0, "rejected": 0, "expired": 0}
        for outcome_name in stats:
            outcome_dir = self.approvals_root / outcome_name
            if outcome_dir.exists():
                stats[outcome_name] = len(list(outcome_dir.glob("*.json")))
        return stats

    # ── Callbacks ────────────────────────────────────────

    def on(self, event: str, callback: Callable) -> None:
        """Register callback for approval events.

        Events: request_created, step_advanced, approved, rejected, expired, escalated
        """
        self._callbacks.setdefault(event, []).append(callback)

    def _fire(self, event: str, request: ApprovalRequest) -> None:
        for cb in self._callbacks.get(event, []):
            try:
                cb(request)
            except Exception as e:
                logger.error(f"Approval callback failed for '{event}': {e}")

    # ── Persistence ──────────────────────────────────────

    def _save_request(self, request: ApprovalRequest) -> Path:
        outcome_dir = self.approvals_root / request.outcome.value
        outcome_dir.mkdir(parents=True, exist_ok=True)
        fp = outcome_dir / f"{request.request_id}.json"
        fp.write_text(json.dumps(request.to_dict(), indent=2), encoding="utf-8")
        return fp

    def _load_request(self, fp: Path) -> ApprovalRequest:
        data = json.loads(fp.read_text(encoding="utf-8"))
        return ApprovalRequest.from_dict(data)

    def _resolve(
        self,
        request: ApprovalRequest,
        outcome: ApprovalOutcome,
        notes: str,
    ) -> None:
        """Finalize a request: move file to outcome directory, fire callbacks."""
        old_path = self.approvals_root / "pending" / f"{request.request_id}.json"

        request.outcome = outcome
        request.resolved_at = datetime.now()
        request.updated_at = datetime.now()
        request.resolution_notes = notes

        new_path = self._save_request(request)
        if old_path.exists() and old_path != new_path:
            old_path.unlink()

        self._fire(outcome.value, request)
        self._log_audit(request, outcome)

        logger.info(f"Request {request.request_id} -> {outcome.value}: {notes}")

    def _log_audit(self, request: ApprovalRequest, outcome: ApprovalOutcome) -> None:
        audit_dir = self.vault_path / "audit_logs" / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        path = audit_dir / f"approvals-{today}.jsonl"
        entry = {
            "timestamp": datetime.now().isoformat(),
            "request_id": request.request_id,
            "outcome": outcome.value,
            "chain": request.chain_name,
            "entity": f"{request.entity_type}:{request.entity_id}",
            "financial_impact": str(request.financial_impact),
            "notes": request.resolution_notes,
        }
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
