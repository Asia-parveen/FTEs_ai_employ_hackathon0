"""Multi-Platform Social Media Agents (DEMO MODE ONLY).

Mock agents for Twitter, LinkedIn, and Instagram that simulate
posting through governance and security checks.
"""

from .agents import (
    BaseSocialAgent,
    TwitterAgent,
    LinkedInAgent,
    InstagramAgent,
    SocialAgentManager,
    PostResult,
)

__all__ = [
    "BaseSocialAgent",
    "TwitterAgent",
    "LinkedInAgent",
    "InstagramAgent",
    "SocialAgentManager",
    "PostResult",
]
