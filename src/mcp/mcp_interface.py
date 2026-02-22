"""MCP (Model Context Protocol) interface for Silver tier email actions.

This module provides an abstract boundary layer for MCP server communication.
It integrates with Claude Code's built-in MCP server for email operations.

NOTE: This is a boundary layer - actual MCP implementation should be provided
by the Claude Code environment during runtime.
"""

from abc import ABC, abstractmethod
from typing import Protocol, Optional, Dict, Any
from dataclasses import dataclass


@dataclass
class MCPEmailAction:
    """Represents an email action to perform via MCP server."""
    recipient: str
    subject: str
    body: str
    task_id: str
    plan_id: Optional[str] = None
    attachments: Optional[list] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for MCP transmission."""
        return {
            "recipient": self.recipient,
            "subject": self.subject,
            "body": self.body,
            "task_id": self.task_id,
            "plan_id": self.plan_id,
            "attachments": self.attachments
        }


@dataclass
class MCPExecutionResult:
    """Result of an MCP email action execution."""
    success: bool
    message_id: Optional[str] = None
    error: Optional[str] = None
    retry_suggested: bool = False
    task_id: str = ""


class MCPClient(Protocol):
    """Protocol defining the MCP client interface.
    
    This abstract interface allows dependency injection and testing
    without depending on actual MCP server implementation.
    """
    
    def send_email(self, mailto: str, subject: str, body: str) -> Dict[str, Any]:
        """Send an email via MCP server."""
        ...
    
    def draft_email(self, mailto: str, subject: str, body: str) -> Dict[str, Any]:
        """Draft an email via MCP server."""
        ...


class DummyMCPClient(MCPClient):
    """Dummy MCP client for testing and fallback.
    
    Used when MCP server is unavailable or for testing purposes.
    """
    
    def send_email(self, mailto: str, subject: str, body: str) -> Dict[str, Any]:
        """Simulate email sending."""
        print(f"[DUMMY MCP] Would send email to {mailto}")
        print(f"  Subject: {subject}")
        return {
            "success": False,
            "error": "MCP server not configured - using dummy client",
            "message_id": None
        }
    
    def draft_email(self, mailto: str, subject: str, body: str) -> Dict[str, Any]:
        """Simulate email drafting."""
        print(f"[DUMMY MCP] Would draft email to {mailto}")
        return {
            "success": False,
            "error": "MCP server not configured - using dummy client",
            "draft_id": None
        }


class MCPInterface:
    """Main MCP interface for Silver tier approval workflow.
    
    This class provides the primary interface for executing email actions
    via MCP server, with fallback to dummy client when needed.
    """
    
    def __init__(self, mcp_client: Optional[MCPClient] = None):
        """Initialize MCP interface with optional client.
        
        Args:
            mcp_client: Optional MCP client implementation. If None, 
                       uses dummy client.
        """
        self.client = mcp_client or DummyMCPClient()
    
    def execute_email_action(self, action: MCPEmailAction) -> MCPExecutionResult:
        """Execute email action via MCP server.
        
        Args:
            action: Email action to execute
            
        Returns:
            Execution result with success status
        """
        try:
            # This would connect to actual MCP server at runtime
            # For now, using dummy implementation
            result = self.client.send_email(
                mailto=action.recipient,
                subject=action.subject,
                body=action.body
            )
            
            return MCPExecutionResult(
                success=result.get("success", False),
                message_id=result.get("message_id"),
                error=result.get("error"),
                retry_suggested=result.get("retry_suggested", True),
                task_id=action.task_id
            )
            
        except Exception as e:
            return MCPExecutionResult(
                success=False,
                error=f"MCP execution error: {e}",
                retry_suggested=True,
                task_id=action.task_id
            )
    
    def check_mcp_available(self) -> bool:
        """Check if MCP server is available for email actions.
        
        Returns:
            True if MCP server is available and ready
        """
        # This would check actual MCP server availability
        # For now, returns False to use dummy client
        return False

