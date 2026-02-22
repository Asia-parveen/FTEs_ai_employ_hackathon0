"""Social Media Governance - TASK-014

Production social media policy enforcement:
- Tone policy: brand voice consistency validation
- Risk filtering: prohibited/review-required content detection
- Approval matrix: auto-approve routine, require approval for promotions/crisis
- Rate limiting: per-platform posting and engagement limits
- Integration with ApprovalEngine for manual approval workflow
- Integration with OperationalModes (SOCIAL_MEDIA capability)
- Vault-persisted posts with full audit trail
"""

import json
import logging
import re
import uuid
from collections import defaultdict
from datetime import datetime, date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Optional, Callable

logger = logging.getLogger(__name__)


# ── Content risk classification ───────────────────────────

class ContentRisk:
    APPROVED = "approved"
    REVIEW_REQUIRED = "review_required"
    PROHIBITED = "prohibited"


class PostStatus:
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"


# ── Tone and risk keyword sets ────────────────────────────

_PROHIBITED_KEYWORDS = [
    "political", "politics", "election", "candidate", "vote for",
    "religion", "religious", "controversial",
    "competitor sucks", "worst company",
    "guaranteed returns", "get rich", "no risk",
    "insider information", "confidential",
]

_REVIEW_REQUIRED_KEYWORDS = [
    "discount", "promo", "sale", "limited time", "offer",
    "partnership", "collaboration", "sponsor",
    "testimonial", "review", "endorsement",
    "crisis", "apology", "sorry", "incident",
    "lawsuit", "legal",
]

_OFFENSIVE_PATTERNS = [
    r"\b(hate|kill|destroy|stupid|idiot)\b",
]

# ── Platform rate limits ──────────────────────────────────

PLATFORM_LIMITS: dict[str, dict] = {
    "facebook": {"posts_per_hour": 1, "posts_per_day": 5, "engagements_per_hour": 50},
    "twitter": {"posts_per_hour": 5, "posts_per_day": 25, "engagements_per_hour": 50},
    "linkedin": {"posts_per_hour": 1, "posts_per_day": 3, "engagements_per_hour": 50},
    "instagram": {"posts_per_hour": 1, "posts_per_day": 3, "engagements_per_hour": 50},
}


class SocialMediaGovernance:
    """Enforces social media policies before any content is published.

    Integrates with:
    - ApprovalEngine: creates approval requests for review_required content
    - OperationalModeManager: checks SOCIAL_MEDIA capability
    """

    def __init__(
        self,
        vault_path: Path,
        mode_manager=None,
        approval_engine=None,
        config: Optional[dict] = None,
    ):
        self.vault_path = vault_path
        self.social_root = vault_path / "communications" / "social_media"
        self._mode_manager = mode_manager
        self._approval_engine = approval_engine
        self._config = config or {}
        self._post_history: dict[str, list[datetime]] = defaultdict(list)
        self._callbacks: dict[str, list[Callable]] = {}

    # ── Content screening pipeline ────────────────────────

    def screen_post(
        self,
        platform: str,
        content: str,
        post_type: str = "standard",
        author: str = "ai_employee",
        metadata: Optional[dict] = None,
    ) -> dict:
        """Screen a social media post through the full governance pipeline.

        Returns a screening result dict with:
        - post_id: unique identifier
        - status: draft/approved/pending_review/rejected
        - risk_level: approved/review_required/prohibited
        - tone_issues: list of tone violations
        - rate_limit_ok: whether platform rate limit allows posting
        - approval_request_id: if review required, the approval request ID
        """
        self._check_capability()

        post_id = f"POST-{uuid.uuid4().hex[:10]}"

        # 1. Tone policy check
        tone_issues = self._check_tone(content)

        # 2. Risk filtering
        risk_level = self._assess_risk(content, post_type)

        # 3. Rate limit check
        rate_ok = self._check_rate_limit(platform)

        # 4. Determine outcome
        status = PostStatus.DRAFT
        approval_request_id = None

        if risk_level == ContentRisk.PROHIBITED:
            status = PostStatus.REJECTED
        elif not rate_ok:
            status = PostStatus.REJECTED
        elif tone_issues:
            status = PostStatus.PENDING_REVIEW
            risk_level = ContentRisk.REVIEW_REQUIRED
        elif risk_level == ContentRisk.REVIEW_REQUIRED:
            status = PostStatus.PENDING_REVIEW
            approval_request_id = self._create_approval(
                post_id, platform, content, author, metadata
            )
        else:
            status = PostStatus.APPROVED

        result = {
            "post_id": post_id,
            "platform": platform,
            "content": content,
            "post_type": post_type,
            "author": author,
            "status": status,
            "risk_level": risk_level,
            "tone_issues": tone_issues,
            "rate_limit_ok": rate_ok,
            "approval_request_id": approval_request_id,
            "screened_at": datetime.now().isoformat(),
            "metadata": metadata or {},
        }

        # Persist the post record
        self._save_post(result)
        self._log_audit("screened", result)

        if status == PostStatus.APPROVED:
            self._record_post_time(platform)

        self._fire("screened", result)
        return result

    def publish_post(self, post_id: str) -> dict:
        """Mark a screened post as published (after approval if needed).

        Only approved posts can be published.
        """
        self._check_capability()

        post = self.get_post(post_id)
        if not post:
            raise ValueError(f"Post {post_id} not found")

        if post["status"] != PostStatus.APPROVED:
            raise ValueError(
                f"Cannot publish post with status '{post['status']}'. Must be approved."
            )

        old_path = self._find_post_file(post_id)
        post["status"] = PostStatus.PUBLISHED
        post["published_at"] = datetime.now().isoformat()

        self._save_post(post)
        if old_path and old_path.exists():
            old_path.unlink()

        self._record_post_time(post["platform"])
        self._log_audit("published", post)
        self._fire("published", post)
        return post

    def approve_post(self, post_id: str) -> dict:
        """Approve a post that was pending review."""
        post = self.get_post(post_id)
        if not post:
            raise ValueError(f"Post {post_id} not found")

        if post["status"] != PostStatus.PENDING_REVIEW:
            raise ValueError(f"Post is not pending review (status={post['status']})")

        old_path = self._find_post_file(post_id)
        post["status"] = PostStatus.APPROVED
        post["approved_at"] = datetime.now().isoformat()

        self._save_post(post)
        if old_path and old_path.exists():
            old_path.unlink()

        self._fire("approved", post)
        return post

    def reject_post(self, post_id: str, reason: str = "") -> dict:
        """Reject a post."""
        post = self.get_post(post_id)
        if not post:
            raise ValueError(f"Post {post_id} not found")

        old_path = self._find_post_file(post_id)
        post["status"] = PostStatus.REJECTED
        post["rejection_reason"] = reason
        post["rejected_at"] = datetime.now().isoformat()

        self._save_post(post)
        if old_path and old_path.exists():
            old_path.unlink()

        self._fire("rejected", post)
        return post

    # ── Tone policy ───────────────────────────────────────

    def _check_tone(self, content: str) -> list[str]:
        """Check content against brand voice guidelines.

        Returns list of tone violation descriptions.
        """
        issues = []
        lower = content.lower()

        # Check for offensive language
        for pattern in _OFFENSIVE_PATTERNS:
            matches = re.findall(pattern, lower)
            if matches:
                issues.append(f"Offensive language detected: {', '.join(matches)}")

        # Check for ALL CAPS (shouting)
        words = content.split()
        caps_words = [w for w in words if w.isupper() and len(w) > 2]
        if len(caps_words) > 2:
            issues.append("Excessive use of ALL CAPS (not professional)")

        # Check excessive punctuation
        if re.search(r'[!?]{3,}', content):
            issues.append("Excessive punctuation (not professional)")

        # Check max hashtags
        hashtags = re.findall(r'#\w+', content)
        if len(hashtags) > 30:
            issues.append(f"Too many hashtags ({len(hashtags)} > 30 max)")

        return issues

    # ── Risk filtering ────────────────────────────────────

    def _assess_risk(self, content: str, post_type: str) -> str:
        """Assess content risk level."""
        lower = content.lower()

        # Check prohibited content
        for kw in _PROHIBITED_KEYWORDS:
            if kw in lower:
                return ContentRisk.PROHIBITED

        # Check review-required content
        for kw in _REVIEW_REQUIRED_KEYWORDS:
            if kw in lower:
                return ContentRisk.REVIEW_REQUIRED

        # Post type-based rules
        if post_type in ("promotion", "partnership", "crisis"):
            return ContentRisk.REVIEW_REQUIRED

        return ContentRisk.APPROVED

    # ── Rate limiting ─────────────────────────────────────

    def _check_rate_limit(self, platform: str) -> bool:
        """Check if posting is within platform rate limits."""
        limits = PLATFORM_LIMITS.get(platform.lower())
        if not limits:
            return True  # Unknown platform, allow

        now = datetime.now()
        history = self._post_history.get(platform.lower(), [])

        # Clean old entries (keep last 24h)
        cutoff_day = now - timedelta(hours=24)
        history = [t for t in history if t > cutoff_day]
        self._post_history[platform.lower()] = history

        # Check hourly limit
        cutoff_hour = now - timedelta(hours=1)
        posts_last_hour = sum(1 for t in history if t > cutoff_hour)
        if posts_last_hour >= limits["posts_per_hour"]:
            return False

        # Check daily limit
        if len(history) >= limits["posts_per_day"]:
            return False

        return True

    def _record_post_time(self, platform: str) -> None:
        self._post_history[platform.lower()].append(datetime.now())

    def get_rate_limit_status(self, platform: str) -> dict:
        """Get current rate limit usage for a platform."""
        limits = PLATFORM_LIMITS.get(platform.lower(), {})
        history = self._post_history.get(platform.lower(), [])

        now = datetime.now()
        cutoff_hour = now - timedelta(hours=1)
        cutoff_day = now - timedelta(hours=24)

        posts_last_hour = sum(1 for t in history if t > cutoff_hour)
        posts_last_day = sum(1 for t in history if t > cutoff_day)

        return {
            "platform": platform,
            "posts_last_hour": posts_last_hour,
            "posts_last_day": posts_last_day,
            "hourly_limit": limits.get("posts_per_hour", "unlimited"),
            "daily_limit": limits.get("posts_per_day", "unlimited"),
            "can_post": self._check_rate_limit(platform),
        }

    # ── Approval integration ──────────────────────────────

    def _create_approval(
        self, post_id: str, platform: str, content: str, author: str, metadata: Optional[dict]
    ) -> Optional[str]:
        """Create an approval request via the ApprovalEngine."""
        if not self._approval_engine:
            return None

        try:
            request = self._approval_engine.create_request(
                chain_name="operational",
                subject=f"Social media post review: {platform}",
                description=f"Post content: {content[:200]}",
                requestor=author,
                entity_type="social_media_post",
                entity_id=post_id,
                metadata={"platform": platform, **(metadata or {})},
            )
            return request.request_id
        except Exception as e:
            logger.error(f"Failed to create approval for post {post_id}: {e}")
            return None

    # ── Queries ───────────────────────────────────────────

    def get_post(self, post_id: str) -> Optional[dict]:
        """Find a post by ID across all status directories."""
        for status in [PostStatus.DRAFT, PostStatus.PENDING_REVIEW, PostStatus.APPROVED,
                       PostStatus.PUBLISHED, PostStatus.REJECTED]:
            fp = self.social_root / "posts" / status / f"{post_id}.json"
            if fp.exists():
                return json.loads(fp.read_text(encoding="utf-8"))
        return None

    def list_posts(self, status: Optional[str] = None, platform: Optional[str] = None) -> list[dict]:
        """List posts with optional filters."""
        statuses = [status] if status else [
            PostStatus.DRAFT, PostStatus.PENDING_REVIEW, PostStatus.APPROVED,
            PostStatus.PUBLISHED, PostStatus.REJECTED,
        ]
        results = []
        for s in statuses:
            d = self.social_root / "posts" / s
            if not d.exists():
                continue
            for fp in d.glob("*.json"):
                try:
                    data = json.loads(fp.read_text(encoding="utf-8"))
                    if platform and data.get("platform", "").lower() != platform.lower():
                        continue
                    results.append(data)
                except (json.JSONDecodeError, KeyError):
                    continue
        return results

    def get_stats(self) -> dict:
        """Social media governance statistics."""
        stats = {}
        for status in [PostStatus.DRAFT, PostStatus.PENDING_REVIEW, PostStatus.APPROVED,
                       PostStatus.PUBLISHED, PostStatus.REJECTED]:
            d = self.social_root / "posts" / status
            stats[status] = len(list(d.glob("*.json"))) if d.exists() else 0
        return stats

    # ── Callbacks ─────────────────────────────────────────

    def on(self, event: str, callback: Callable) -> None:
        self._callbacks.setdefault(event, []).append(callback)

    def _fire(self, event: str, data: dict) -> None:
        for cb in self._callbacks.get(event, []):
            try:
                cb(data)
            except Exception as e:
                logger.error(f"Social media callback failed for '{event}': {e}")

    # ── Internal helpers ──────────────────────────────────

    def _check_capability(self) -> None:
        if self._mode_manager:
            from src.resilience.operational_modes import Capability
            self._mode_manager.require_capability(Capability.SOCIAL_MEDIA)

    def _save_post(self, post: dict) -> Path:
        status = post.get("status", PostStatus.DRAFT)
        post_dir = self.social_root / "posts" / status
        post_dir.mkdir(parents=True, exist_ok=True)
        fp = post_dir / f"{post['post_id']}.json"
        fp.write_text(json.dumps(post, indent=2), encoding="utf-8")
        return fp

    def _find_post_file(self, post_id: str) -> Optional[Path]:
        for status in [PostStatus.DRAFT, PostStatus.PENDING_REVIEW, PostStatus.APPROVED,
                       PostStatus.PUBLISHED, PostStatus.REJECTED]:
            fp = self.social_root / "posts" / status / f"{post_id}.json"
            if fp.exists():
                return fp
        return None

    def _log_audit(self, event_type: str, post: dict) -> None:
        audit_dir = self.vault_path / "audit_logs" / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)
        today = date.today().isoformat()
        fp = audit_dir / f"social-media-{today}.jsonl"
        entry = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "post_id": post.get("post_id"),
            "platform": post.get("platform"),
            "status": post.get("status"),
            "risk_level": post.get("risk_level"),
            "author": post.get("author"),
        }
        with open(fp, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
