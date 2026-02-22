"""Tests for Multi-Platform Social Media Agents."""

import json
import pytest
from pathlib import Path
from unittest.mock import Mock

from src.social_agents.agents import (
    BaseSocialAgent,
    TwitterAgent,
    LinkedInAgent,
    InstagramAgent,
    SocialAgentManager,
    PostResult,
    PostStatus,
    Platform,
)


# ── Individual Agent tests ─────────────────────────────────


class TestTwitterAgent:
    def test_platform_properties(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        assert agent.platform == Platform.TWITTER
        assert agent.max_length == 280
        assert agent.platform_name == "Twitter/X"

    def test_post_success(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        result = agent.post("Hello from AI Employee! #GoldTier")
        assert result.status == PostStatus.PUBLISHED
        assert result.platform == "twitter"
        assert result.governance_passed is True
        assert result.published_at is not None

    def test_post_too_long(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        result = agent.post("x" * 281)
        assert result.status == PostStatus.REJECTED
        assert "exceeds" in result.rejection_reason

    def test_post_empty(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        result = agent.post("")
        assert result.status == PostStatus.REJECTED
        assert "empty" in result.rejection_reason.lower()

    def test_post_saves_to_vault(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        result = agent.post("Test tweet for vault persistence")
        post_dir = tmp_path / "social_media" / "posts" / "twitter"
        assert post_dir.exists()
        files = list(post_dir.glob("*.json"))
        assert len(files) == 1
        data = json.loads(files[0].read_text(encoding="utf-8"))
        assert data["platform"] == "twitter"
        assert data["status"] == "published"


class TestLinkedInAgent:
    def test_platform_properties(self, tmp_path):
        agent = LinkedInAgent(tmp_path)
        assert agent.platform == Platform.LINKEDIN
        assert agent.max_length == 3000
        assert agent.platform_name == "LinkedIn"

    def test_post_success(self, tmp_path):
        agent = LinkedInAgent(tmp_path)
        result = agent.post("Excited to share our Gold Tier AI Employee launch!")
        assert result.status == PostStatus.PUBLISHED

    def test_post_too_long(self, tmp_path):
        agent = LinkedInAgent(tmp_path)
        result = agent.post("x" * 3001)
        assert result.status == PostStatus.REJECTED


class TestInstagramAgent:
    def test_platform_properties(self, tmp_path):
        agent = InstagramAgent(tmp_path)
        assert agent.platform == Platform.INSTAGRAM
        assert agent.max_length == 2200
        assert agent.platform_name == "Instagram"

    def test_post_success(self, tmp_path):
        agent = InstagramAgent(tmp_path)
        result = agent.post("Check out our new AI features! #AI #Automation")
        assert result.status == PostStatus.PUBLISHED

    def test_post_too_long(self, tmp_path):
        agent = InstagramAgent(tmp_path)
        result = agent.post("x" * 2201)
        assert result.status == PostStatus.REJECTED


# ── Governance integration tests ───────────────────────────


class TestGovernanceIntegration:
    def test_post_rejected_by_governance(self, tmp_path):
        mock_gov = Mock()
        mock_gov.screen_post.return_value = {
            "status": "rejected",
            "risk_level": "prohibited",
            "tone_issues": [],
        }
        agent = TwitterAgent(tmp_path, governance=mock_gov)
        result = agent.post("Some prohibited content")
        assert result.status == PostStatus.REJECTED
        assert result.governance_passed is False
        assert "Governance" in result.rejection_reason

    def test_post_approved_by_governance(self, tmp_path):
        mock_gov = Mock()
        mock_gov.screen_post.return_value = {
            "status": "approved",
            "risk_level": "approved",
            "tone_issues": [],
        }
        agent = TwitterAgent(tmp_path, governance=mock_gov)
        result = agent.post("Professional business update")
        assert result.status == PostStatus.PUBLISHED
        assert result.governance_passed is True

    def test_governance_called_with_correct_params(self, tmp_path):
        mock_gov = Mock()
        mock_gov.screen_post.return_value = {"status": "approved"}
        agent = LinkedInAgent(tmp_path, governance=mock_gov)
        agent.post("Test content", post_type="promotion")
        mock_gov.screen_post.assert_called_once_with(
            platform="linkedin",
            content="Test content",
            post_type="promotion",
            author="ai_employee",
            metadata=None,
        )


# ── Agent stats tests ─────────────────────────────────────


class TestAgentStats:
    def test_stats_empty(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        stats = agent.get_stats()
        assert stats["total_posts"] == 0
        assert stats["published"] == 0
        assert stats["rejected"] == 0

    def test_stats_after_posts(self, tmp_path):
        agent = TwitterAgent(tmp_path)
        agent.post("Good tweet")
        agent.post("")  # rejected
        stats = agent.get_stats()
        assert stats["total_posts"] == 2
        assert stats["published"] == 1
        assert stats["rejected"] == 1


# ── SocialAgentManager tests ──────────────────────────────


class TestSocialAgentManager:
    def test_register_defaults(self, tmp_path):
        manager = SocialAgentManager(tmp_path)
        count = manager.register_defaults()
        assert count == 3
        assert manager.agent_count == 3
        assert "twitter" in manager.platform_names
        assert "linkedin" in manager.platform_names
        assert "instagram" in manager.platform_names

    def test_post_to_platform(self, tmp_path):
        manager = SocialAgentManager(tmp_path)
        manager.register_defaults()
        result = manager.post_to_platform("twitter", "Hello Twitter!")
        assert result.status == PostStatus.PUBLISHED
        assert result.platform == "twitter"

    def test_post_to_unknown_platform(self, tmp_path):
        manager = SocialAgentManager(tmp_path)
        result = manager.post_to_platform("tiktok", "Hello TikTok!")
        assert result.status == PostStatus.FAILED
        assert "No agent" in result.rejection_reason

    def test_post_to_all(self, tmp_path):
        manager = SocialAgentManager(tmp_path)
        manager.register_defaults()
        results = manager.post_to_all("Cross-platform announcement!")
        assert len(results) == 3
        published = [r for r in results if r.status == PostStatus.PUBLISHED]
        assert len(published) == 3

    def test_get_all_stats(self, tmp_path):
        manager = SocialAgentManager(tmp_path)
        manager.register_defaults()
        manager.post_to_all("Test post")
        stats = manager.get_all_stats()
        assert stats["summary"]["platforms"] == 3
        assert stats["summary"]["total_published"] == 3

    def test_get_agent(self, tmp_path):
        manager = SocialAgentManager(tmp_path)
        manager.register_defaults()
        agent = manager.get_agent("linkedin")
        assert isinstance(agent, LinkedInAgent)
        assert manager.get_agent("unknown") is None


# ── PostResult tests ───────────────────────────────────────


class TestPostResult:
    def test_to_dict(self):
        result = PostResult(
            post_id="TEST-001",
            platform="twitter",
            status=PostStatus.PUBLISHED,
            content="Hello world",
            published_at="2026-02-23T12:00:00",
        )
        d = result.to_dict()
        assert d["post_id"] == "TEST-001"
        assert d["status"] == "published"
        assert d["platform"] == "twitter"

    def test_default_metadata(self):
        result = PostResult(
            post_id="TEST-002",
            platform="linkedin",
            status=PostStatus.DRAFT,
            content="Draft",
        )
        assert result.metadata == {}
        assert result.rejection_reason is None
