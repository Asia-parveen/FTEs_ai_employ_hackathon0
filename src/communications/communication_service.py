"""Client Communications Service - TASK-008

Production communication management:
- Categorise and route incoming communications
- Auto-prioritise based on content analysis
- Escalate high-priority or complaint items
- Generate templated responses
- Send responses via email
- Vault-persisted records with full audit trail
- Integration with OperationalModes (PROCESS_EMAILS capability)
"""

import json
import logging
import re
from datetime import datetime, date
from pathlib import Path
from typing import Optional, Callable

from src.models.communication import (
    Communication,
    Channel,
    Direction,
    CommCategory,
    CommPriority,
    CommStatus,
)
from .email_sender import EmailSender, get_default_email_sender

logger = logging.getLogger(__name__)

# ── Keyword-based categorisation rules ────────────────────

_CATEGORY_KEYWORDS: dict[CommCategory, list[str]] = {
    CommCategory.COMPLAINT: [
        "complaint", "unhappy", "disappointed", "unacceptable", "refund",
        "terrible", "worst", "angry", "disgusted", "lawsuit",
    ],
    CommCategory.SUPPORT: [
        "help", "issue", "problem", "error", "broken", "not working",
        "bug", "fix", "support", "assistance",
    ],
    CommCategory.SALES: [
        "pricing", "quote", "proposal", "discount", "purchase",
        "subscription", "upgrade", "plan", "demo", "trial",
    ],
    CommCategory.FEEDBACK: [
        "feedback", "suggestion", "recommend", "improve", "feature request",
        "love", "great", "excellent",
    ],
}

_PRIORITY_ESCALATION_KEYWORDS: list[str] = [
    "urgent", "asap", "immediately", "critical", "emergency",
    "legal", "lawyer", "lawsuit", "deadline", "overdue",
]

# ── Response templates ────────────────────────────────────

RESPONSE_TEMPLATES: dict[CommCategory, str] = {
    CommCategory.GENERAL: (
        "Dear {client_name},\n\n"
        "Thank you for reaching out. We have received your message "
        "and will respond within 24 hours.\n\n"
        "Reference: {comm_id}\n\nBest regards,\nSupport Team"
    ),
    CommCategory.SUPPORT: (
        "Dear {client_name},\n\n"
        "We have received your support request regarding: {subject}\n\n"
        "A team member has been assigned and will follow up shortly. "
        "Your reference number is {comm_id}.\n\n"
        "Best regards,\nSupport Team"
    ),
    CommCategory.COMPLAINT: (
        "Dear {client_name},\n\n"
        "We sincerely apologise for the inconvenience. Your complaint "
        "has been escalated to our management team for priority review.\n\n"
        "Reference: {comm_id}\n\n"
        "We will be in touch within 4 hours.\n\nBest regards,\nCustomer Relations"
    ),
    CommCategory.SALES: (
        "Dear {client_name},\n\n"
        "Thank you for your interest! A member of our sales team "
        "will contact you within 24 hours to discuss your requirements.\n\n"
        "Reference: {comm_id}\n\nBest regards,\nSales Team"
    ),
    CommCategory.FEEDBACK: (
        "Dear {client_name},\n\n"
        "Thank you for your valuable feedback. We appreciate you taking "
        "the time to share your thoughts with us.\n\n"
        "Reference: {comm_id}\n\nBest regards,\nCustomer Success Team"
    ),
}


class CommunicationService:
    """Manages the full lifecycle of client communications.

    Integrates with:
    - OperationalModeManager: checks PROCESS_EMAILS capability
    - Escalation: auto-escalates complaints and urgent items
    """

    def __init__(
        self,
        vault_path: Path,
        mode_manager=None,
        config: Optional[dict] = None,
        email_sender: Optional[EmailSender] = None,
    ):
        self.vault_path = vault_path
        self.comms_root = vault_path / "communications"
        self.records_root = self.comms_root / "client_records"
        self._mode_manager = mode_manager
        self._config = config or {}
        self._email_sender = email_sender or get_default_email_sender()
        self._callbacks: dict[str, list[Callable]] = {}

    # ── Receive & categorise ──────────────────────────────

    def receive_communication(
        self,
        client_id: str,
        channel: Channel,
        subject: str,
        content: str,
        direction: Direction = Direction.INBOUND,
        category: Optional[CommCategory] = None,
        priority: Optional[CommPriority] = None,
        metadata: Optional[dict] = None,
    ) -> Communication:
        """Receive and process a new communication.

        Auto-categorises and auto-prioritises if not provided.
        Escalates complaints and urgent items automatically.
        """
        self._check_capability()

        if category is None:
            category = self._categorise(subject, content)
        if priority is None:
            priority = self._assess_priority(subject, content, category)

        comm = Communication(
            client_id=client_id,
            channel=channel,
            direction=direction,
            category=category,
            priority=priority,
            subject=subject,
            content=content,
            metadata=metadata or {},
        )

        errors = comm.validate()
        if errors:
            raise ValueError(f"Communication validation failed: {'; '.join(errors)}")

        # Move to pending
        comm.transition_to(CommStatus.PENDING)

        # Auto-escalate complaints and urgent
        if category == CommCategory.COMPLAINT or priority == CommPriority.URGENT:
            comm.escalate()

        self._save_communication(comm)
        self._log_audit("received", comm)
        self._fire("received", comm)

        logger.info(
            f"Communication {comm.communication_id} received: "
            f"category={category.value}, priority={priority.value}"
        )
        return comm

    # ── Assign & work ─────────────────────────────────────

    def assign(self, communication_id: str, assigned_to: str) -> Communication:
        """Assign a communication to a handler."""
        comm = self.get_communication(communication_id)
        if not comm:
            raise ValueError(f"Communication {communication_id} not found")

        old_path = self._find_file(communication_id)
        comm.assigned_to = assigned_to
        if comm.status in (CommStatus.PENDING, CommStatus.RECEIVED, CommStatus.ESCALATED):
            comm.transition_to(CommStatus.IN_PROGRESS)

        self._save_communication(comm)
        if old_path and old_path.exists():
            old_path.unlink()

        self._fire("assigned", comm)
        return comm

    def complete(
        self,
        communication_id: str,
        response_content: str = "",
        satisfaction_score: Optional[int] = None,
    ) -> Communication:
        """Mark a communication as completed."""
        comm = self.get_communication(communication_id)
        if not comm:
            raise ValueError(f"Communication {communication_id} not found")

        old_path = self._find_file(communication_id)
        comm.response_content = response_content
        comm.satisfaction_score = satisfaction_score
        comm.transition_to(CommStatus.COMPLETED)

        self._save_communication(comm)
        if old_path and old_path.exists():
            old_path.unlink()

        self._log_audit("completed", comm)
        self._fire("completed", comm)
        return comm

    def escalate(self, communication_id: str, reason: str = "") -> Communication:
        """Manually escalate a communication."""
        comm = self.get_communication(communication_id)
        if not comm:
            raise ValueError(f"Communication {communication_id} not found")

        old_path = self._find_file(communication_id)
        comm.escalate()
        comm.metadata["escalation_reason"] = reason

        self._save_communication(comm)
        if old_path and old_path.exists():
            old_path.unlink()

        self._log_audit("escalated", comm)
        self._fire("escalated", comm)
        return comm

    # ── Response generation ───────────────────────────────

    def generate_response(
        self,
        communication_id: str,
        client_name: str = "Valued Customer",
    ) -> str:
        """Generate a templated response for a communication."""
        comm = self.get_communication(communication_id)
        if not comm:
            raise ValueError(f"Communication {communication_id} not found")

        template = RESPONSE_TEMPLATES.get(comm.category, RESPONSE_TEMPLATES[CommCategory.GENERAL])
        return template.format(
            client_name=client_name,
            comm_id=comm.communication_id,
            subject=comm.subject,
        )

    def send_response_email(
        self,
        communication_id: str,
        to_address: str,
        client_name: str = "Valued Customer",
        subject_prefix: str = "",
    ) -> bool:
        """Generate and send a response email for a communication.

        Args:
            communication_id: ID of the communication to respond to
            to_address: Email address to send the response to
            client_name: Name of the client for personalization
            subject_prefix: Optional prefix for the email subject

        Returns:
            True if email was sent successfully, False otherwise
        """
        comm = self.get_communication(communication_id)
        if not comm:
            raise ValueError(f"Communication {communication_id} not found")

        # Generate the response content
        response_content = self.generate_response(communication_id, client_name)

        # Create subject with optional prefix
        subject = f"{subject_prefix}{comm.subject}" if subject_prefix else f"Re: {comm.subject}"

        # Send the email
        success = self._email_sender.send_communication_response(
            to_address=to_address,
            subject=subject,
            body=response_content,
            communication_id=comm.communication_id,
            client_name=client_name
        )

        if success:
            # Update the communication with the response content
            old_path = self._find_file(communication_id)
            comm.response_content = response_content
            new_path = self._save_communication(comm)
            if old_path and old_path.exists() and old_path != new_path:
                old_path.unlink()

            self._log_audit("response_sent", comm)
            self._fire("response_sent", comm)

            logger.info(f"Response email sent for communication {communication_id}")
        else:
            logger.error(f"Failed to send response email for communication {communication_id}")

        return success

    # ── Queries ───────────────────────────────────────────

    def get_communication(self, communication_id: str) -> Optional[Communication]:
        """Find a communication by ID across all status directories."""
        for status in CommStatus:
            fp = self.records_root / status.value / f"{communication_id}.json"
            if fp.exists():
                return Communication.load_from_vault(fp)
        return None

    def list_communications(
        self,
        status: Optional[CommStatus] = None,
        client_id: Optional[str] = None,
        category: Optional[CommCategory] = None,
    ) -> list[Communication]:
        """List communications with optional filters."""
        statuses = [status] if status else list(CommStatus)
        results = []
        for s in statuses:
            status_dir = self.records_root / s.value
            if not status_dir.exists():
                continue
            for fp in status_dir.glob("*.json"):
                try:
                    comm = Communication.load_from_vault(fp)
                    if client_id and comm.client_id != client_id:
                        continue
                    if category and comm.category != category:
                        continue
                    results.append(comm)
                except (json.JSONDecodeError, KeyError):
                    continue
        return sorted(results, key=lambda c: c.timestamp, reverse=True)

    def get_escalated(self) -> list[Communication]:
        """Return all currently escalated communications."""
        return self.list_communications(status=CommStatus.ESCALATED)

    def get_stats(self) -> dict:
        """Communication statistics by status."""
        stats = {}
        for s in CommStatus:
            d = self.records_root / s.value
            stats[s.value] = len(list(d.glob("*.json"))) if d.exists() else 0
        return stats

    # ── Callbacks ─────────────────────────────────────────

    def on(self, event: str, callback: Callable) -> None:
        self._callbacks.setdefault(event, []).append(callback)

    def _fire(self, event: str, comm: Communication) -> None:
        for cb in self._callbacks.get(event, []):
            try:
                cb(comm)
            except Exception as e:
                logger.error(f"Communication callback failed for '{event}': {e}")

    # ── Internal helpers ──────────────────────────────────

    def _categorise(self, subject: str, content: str) -> CommCategory:
        """Keyword-based categorisation."""
        text = f"{subject} {content}".lower()
        scores: dict[CommCategory, int] = {}
        for cat, keywords in _CATEGORY_KEYWORDS.items():
            scores[cat] = sum(1 for kw in keywords if kw in text)
        best = max(scores, key=scores.get)  # type: ignore[arg-type]
        return best if scores[best] > 0 else CommCategory.GENERAL

    def _assess_priority(
        self, subject: str, content: str, category: CommCategory
    ) -> CommPriority:
        """Assess priority from content keywords and category."""
        text = f"{subject} {content}".lower()
        if any(kw in text for kw in _PRIORITY_ESCALATION_KEYWORDS):
            return CommPriority.URGENT
        if category == CommCategory.COMPLAINT:
            return CommPriority.HIGH
        if category == CommCategory.SUPPORT:
            return CommPriority.NORMAL
        return CommPriority.LOW

    def _check_capability(self) -> None:
        if self._mode_manager:
            from src.resilience.operational_modes import Capability
            self._mode_manager.require_capability(Capability.PROCESS_EMAILS)

    def _save_communication(self, comm: Communication) -> Path:
        return comm.save_to_vault(self.vault_path)

    def _find_file(self, communication_id: str) -> Optional[Path]:
        for status in CommStatus:
            fp = self.records_root / status.value / f"{communication_id}.json"
            if fp.exists():
                return fp
        return None

    def _log_audit(self, event_type: str, comm: Communication) -> None:
        audit_dir = self.vault_path / "audit_logs" / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        fp = audit_dir / f"communications-{today}.jsonl"
        entry = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "communication_id": comm.communication_id,
            "client_id": comm.client_id,
            "category": comm.category.value,
            "priority": comm.priority.value,
            "status": comm.status.value,
            "channel": comm.channel.value,
        }
        with open(fp, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
