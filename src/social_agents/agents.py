"""Multi-Platform Social Media Agents (DEMO MODE ONLY).

Mock agents for Twitter, LinkedIn, and Instagram that:
- Generate platform-appropriate content
- Run governance + security checks before posting
- Save posts to vault as JSON files
- Track posting history and stats

No real APIs are called — all operations are simulated.
"""

import json
import logging
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)


class Platform(Enum):
    TWITTER = "twitter"
    LINKEDIN = "linkedin"
    INSTAGRAM = "instagram"


class PostStatus(Enum):
    DRAFT = "draft"
    SCREENED = "screened"
    PUBLISHED = "published"
    REJECTED = "rejected"
    FAILED = "failed"


@dataclass
class PostResult:
    """Result of a social media post attempt."""

    post_id: str
    platform: str
    status: PostStatus
    content: str
    governance_passed: bool = True
    rejection_reason: Optional[str] = None
    published_at: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "post_id": self.post_id,
            "platform": self.platform,
            "status": self.status.value,
            "content": self.content,
            "governance_passed": self.governance_passed,
            "rejection_reason": self.rejection_reason,
            "published_at": self.published_at,
            "metadata": self.metadata,
        }


class BaseSocialAgent(ABC):
    """Abstract base class for social media platform agents.

    Each agent handles:
    - Content formatting for its platform
    - Character/media limit validation
    - Mock posting (no real API calls)
    """

    def __init__(self, vault_path: Path, governance=None):
        self.vault_path = vault_path
        self._governance = governance
        self._post_history: list[PostResult] = []

    @property
    @abstractmethod
    def platform(self) -> Platform:
        """Platform this agent handles."""

    @property
    @abstractmethod
    def max_length(self) -> int:
        """Maximum content length for the platform."""

    @property
    @abstractmethod
    def platform_name(self) -> str:
        """Human-readable platform name."""

    def validate_content(self, content: str) -> tuple[bool, Optional[str]]:
        """Validate content meets platform requirements."""
        if not content or not content.strip():
            return False, "Content cannot be empty"
        if len(content) > self.max_length:
            return False, f"Content exceeds {self.platform_name} limit ({len(content)}/{self.max_length} chars)"
        return True, None

    def post(self, content: str, post_type: str = "standard", metadata: Optional[dict] = None) -> PostResult:
        """Post content through governance checks and mock publishing."""
        post_id = f"{self.platform.value.upper()}-{uuid.uuid4().hex[:10]}"

        # Validate content format
        valid, error = self.validate_content(content)
        if not valid:
            result = PostResult(
                post_id=post_id,
                platform=self.platform.value,
                status=PostStatus.REJECTED,
                content=content,
                governance_passed=False,
                rejection_reason=error,
                metadata=metadata or {},
            )
            self._post_history.append(result)
            return result

        # Run governance screening if available
        if self._governance:
            screening = self._governance.screen_post(
                platform=self.platform.value,
                content=content,
                post_type=post_type,
                author="ai_employee",
                metadata=metadata,
            )
            if screening["status"] == "rejected":
                result = PostResult(
                    post_id=post_id,
                    platform=self.platform.value,
                    status=PostStatus.REJECTED,
                    content=content,
                    governance_passed=False,
                    rejection_reason=f"Governance: risk={screening['risk_level']}, tone={screening.get('tone_issues', [])}",
                    metadata=metadata or {},
                )
                self._post_history.append(result)
                return result

        # Mock publish (no real API call)
        now = datetime.now().isoformat()
        result = PostResult(
            post_id=post_id,
            platform=self.platform.value,
            status=PostStatus.PUBLISHED,
            content=content,
            governance_passed=True,
            published_at=now,
            metadata=metadata or {},
        )

        self._post_history.append(result)
        self._save_post(result)
        return result

    def get_stats(self) -> dict:
        """Get posting statistics."""
        total = len(self._post_history)
        published = sum(1 for p in self._post_history if p.status == PostStatus.PUBLISHED)
        rejected = sum(1 for p in self._post_history if p.status == PostStatus.REJECTED)
        return {
            "platform": self.platform.value,
            "total_posts": total,
            "published": published,
            "rejected": rejected,
        }

    def _save_post(self, result: PostResult) -> None:
        """Save published post to vault."""
        try:
            posts_dir = self.vault_path / "social_media" / "posts" / self.platform.value
            posts_dir.mkdir(parents=True, exist_ok=True)
            filepath = posts_dir / f"{result.post_id}.json"
            filepath.write_text(
                json.dumps(result.to_dict(), indent=2, default=str),
                encoding="utf-8",
            )
        except OSError as e:
            logger.warning(f"Failed to save post: {e}")


class TwitterAgent(BaseSocialAgent):
    """Twitter/X platform agent (mock mode)."""

    @property
    def platform(self) -> Platform:
        return Platform.TWITTER

    @property
    def max_length(self) -> int:
        return 280

    @property
    def platform_name(self) -> str:
        return "Twitter/X"


class LinkedInAgent(BaseSocialAgent):
    """LinkedIn platform agent (mock mode)."""

    @property
    def platform(self) -> Platform:
        return Platform.LINKEDIN

    @property
    def max_length(self) -> int:
        return 3000

    @property
    def platform_name(self) -> str:
        return "LinkedIn"


class InstagramAgent(BaseSocialAgent):
    """Instagram platform agent (mock mode)."""

    @property
    def platform(self) -> Platform:
        return Platform.INSTAGRAM

    @property
    def max_length(self) -> int:
        return 2200

    @property
    def platform_name(self) -> str:
        return "Instagram"


class SocialAgentManager:
    """Manages all social media agents and coordinates multi-platform posting.

    Provides a unified interface for:
    - Registering platform agents
    - Cross-platform posting
    - Aggregated statistics
    - Vault persistence of all posts
    """

    def __init__(self, vault_path: Path, governance=None):
        self.vault_path = vault_path
        self._governance = governance
        self._agents: dict[str, BaseSocialAgent] = {}

    def register_agent(self, agent: BaseSocialAgent) -> None:
        """Register a platform agent."""
        self._agents[agent.platform.value] = agent

    def register_defaults(self) -> int:
        """Register all default platform agents. Returns count registered."""
        agents = [
            TwitterAgent(self.vault_path, self._governance),
            LinkedInAgent(self.vault_path, self._governance),
            InstagramAgent(self.vault_path, self._governance),
        ]
        for agent in agents:
            self.register_agent(agent)
        return len(agents)

    def get_agent(self, platform: str) -> Optional[BaseSocialAgent]:
        """Get agent by platform name."""
        return self._agents.get(platform.lower())

    def post_to_platform(self, platform: str, content: str, **kwargs) -> PostResult:
        """Post to a specific platform."""
        agent = self.get_agent(platform)
        if not agent:
            return PostResult(
                post_id=f"ERR-{uuid.uuid4().hex[:10]}",
                platform=platform,
                status=PostStatus.FAILED,
                content=content,
                governance_passed=False,
                rejection_reason=f"No agent registered for platform '{platform}'",
            )
        return agent.post(content, **kwargs)

    def post_to_all(self, content: str, **kwargs) -> list[PostResult]:
        """Post same content to all registered platforms."""
        results = []
        for agent in self._agents.values():
            result = agent.post(content, **kwargs)
            results.append(result)
        return results

    def get_all_stats(self) -> dict:
        """Get aggregated stats across all platforms."""
        stats = {}
        total_published = 0
        total_rejected = 0
        for name, agent in self._agents.items():
            s = agent.get_stats()
            stats[name] = s
            total_published += s["published"]
            total_rejected += s["rejected"]
        stats["summary"] = {
            "platforms": len(self._agents),
            "total_published": total_published,
            "total_rejected": total_rejected,
        }
        return stats

    @property
    def platform_names(self) -> list[str]:
        return list(self._agents.keys())

    @property
    def agent_count(self) -> int:
        return len(self._agents)
