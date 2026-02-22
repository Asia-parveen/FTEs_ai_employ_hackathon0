"""Communication data model for Client Communications Module (TASK-008).

Entities: Communication, ResponseTemplate
State machine: received → pending → in_progress → completed/escalated
"""

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


class Channel(Enum):
    EMAIL = "email"
    PHONE = "phone"
    CHAT = "chat"
    SOCIAL_MEDIA = "social_media"
    OTHER = "other"


class Direction(Enum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class CommCategory(Enum):
    GENERAL = "general"
    SUPPORT = "support"
    SALES = "sales"
    COMPLAINT = "complaint"
    FEEDBACK = "feedback"


class CommPriority(Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"


class CommStatus(Enum):
    RECEIVED = "received"
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    ESCALATED = "escalated"


COMM_TRANSITIONS = {
    CommStatus.RECEIVED: [CommStatus.PENDING, CommStatus.IN_PROGRESS, CommStatus.ESCALATED],
    CommStatus.PENDING: [CommStatus.IN_PROGRESS, CommStatus.ESCALATED, CommStatus.COMPLETED],
    CommStatus.IN_PROGRESS: [CommStatus.COMPLETED, CommStatus.ESCALATED],
    CommStatus.ESCALATED: [CommStatus.IN_PROGRESS, CommStatus.COMPLETED],
    CommStatus.COMPLETED: [],
}


def _gen_comm_id() -> str:
    return f"COMM-{uuid.uuid4().hex[:12]}"


@dataclass
class Communication:
    """A single client communication record."""

    client_id: str
    channel: Channel
    direction: Direction
    category: CommCategory
    subject: str
    content: str
    communication_id: str = field(default_factory=_gen_comm_id)
    priority: CommPriority = CommPriority.NORMAL
    status: CommStatus = CommStatus.RECEIVED
    timestamp: datetime = field(default_factory=datetime.now)
    escalation_level: int = 0
    assigned_to: str = ""
    resolution_time: Optional[float] = None  # seconds
    satisfaction_score: Optional[int] = None
    response_content: str = ""
    metadata: dict = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def validate(self) -> list[str]:
        errors = []
        if not self.client_id:
            errors.append("client_id is required")
        if not self.subject:
            errors.append("subject is required")
        if not self.content:
            errors.append("content is required")
        return errors

    def transition_to(self, new_status: CommStatus) -> None:
        allowed = COMM_TRANSITIONS.get(self.status, [])
        if new_status not in allowed:
            raise ValueError(
                f"Cannot transition communication from {self.status.value} to {new_status.value}"
            )
        self.status = new_status
        self.updated_at = datetime.now()
        if new_status == CommStatus.COMPLETED and self.resolution_time is None:
            self.resolution_time = (datetime.now() - self.created_at).total_seconds()

    def escalate(self) -> None:
        self.escalation_level += 1
        if self.status != CommStatus.ESCALATED:
            self.transition_to(CommStatus.ESCALATED)

    def to_dict(self) -> dict:
        return {
            "communication_id": self.communication_id,
            "client_id": self.client_id,
            "channel": self.channel.value,
            "direction": self.direction.value,
            "category": self.category.value,
            "priority": self.priority.value,
            "status": self.status.value,
            "subject": self.subject,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "escalation_level": self.escalation_level,
            "assigned_to": self.assigned_to,
            "resolution_time": self.resolution_time,
            "satisfaction_score": self.satisfaction_score,
            "response_content": self.response_content,
            "metadata": self.metadata,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def save_to_vault(self, vault_path: Path) -> Path:
        status_dir = vault_path / "communications" / "client_records" / self.status.value
        status_dir.mkdir(parents=True, exist_ok=True)
        fp = status_dir / f"{self.communication_id}.json"
        fp.write_text(self.to_json(), encoding="utf-8")
        return fp

    @classmethod
    def from_dict(cls, data: dict) -> "Communication":
        return cls(
            communication_id=data.get("communication_id", _gen_comm_id()),
            client_id=data["client_id"],
            channel=Channel(data["channel"]),
            direction=Direction(data["direction"]),
            category=CommCategory(data["category"]),
            priority=CommPriority(data.get("priority", "normal")),
            status=CommStatus(data.get("status", "received")),
            subject=data["subject"],
            content=data["content"],
            timestamp=datetime.fromisoformat(data["timestamp"])
            if isinstance(data.get("timestamp"), str)
            else data.get("timestamp", datetime.now()),
            escalation_level=data.get("escalation_level", 0),
            assigned_to=data.get("assigned_to", ""),
            resolution_time=data.get("resolution_time"),
            satisfaction_score=data.get("satisfaction_score"),
            response_content=data.get("response_content", ""),
            metadata=data.get("metadata", {}),
            created_at=datetime.fromisoformat(data["created_at"])
            if isinstance(data.get("created_at"), str)
            else data.get("created_at", datetime.now()),
            updated_at=datetime.fromisoformat(data["updated_at"])
            if isinstance(data.get("updated_at"), str)
            else data.get("updated_at", datetime.now()),
        )

    @classmethod
    def load_from_vault(cls, file_path: Path) -> "Communication":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return cls.from_dict(data)
