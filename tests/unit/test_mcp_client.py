"""Tests for Silver tier MCP interface."""

import pytest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.mcp.mcp_interface import (
    MCPInterface,
    MCPEmailAction,
    MCPExecutionResult,
    DummyMCPClient,
)


def test_dummy_client_send_email_returns_failure():
    """DummyMCPClient.send_email should return success=False."""
    client = DummyMCPClient()
    result = client.send_email("test@example.com", "Test Subject", "Test Body")
    assert result["success"] is False
    assert "error" in result
    assert "dummy" in result["error"].lower() or "not configured" in result["error"].lower()


def test_dummy_client_draft_email_returns_failure():
    """DummyMCPClient.draft_email should return success=False."""
    client = DummyMCPClient()
    result = client.draft_email("test@example.com", "Test Subject", "Test Body")
    assert result["success"] is False
    assert "error" in result


def test_mcp_interface_uses_dummy_by_default():
    """MCPInterface should use DummyMCPClient when no client provided."""
    mcp = MCPInterface()
    assert isinstance(mcp.client, DummyMCPClient)


def test_mcp_interface_execute_email_action():
    """MCPInterface.execute_email_action should return MCPExecutionResult."""
    mcp = MCPInterface()
    action = MCPEmailAction(
        recipient="test@example.com",
        subject="Test Subject",
        body="Test Body",
        task_id="task_001",
    )
    result = mcp.execute_email_action(action)
    assert isinstance(result, MCPExecutionResult)
    assert result.success is False  # Dummy client always fails
    assert result.task_id == "task_001"


def test_mcp_interface_check_available_returns_false():
    """MCPInterface.check_mcp_available should return False for dummy."""
    mcp = MCPInterface()
    assert mcp.check_mcp_available() is False


def test_mcp_email_action_to_dict():
    """MCPEmailAction.to_dict should return all fields."""
    action = MCPEmailAction(
        recipient="test@example.com",
        subject="Test Subject",
        body="Test Body",
        task_id="task_001",
        plan_id="plan_abc",
    )
    d = action.to_dict()
    assert d["recipient"] == "test@example.com"
    assert d["subject"] == "Test Subject"
    assert d["body"] == "Test Body"
    assert d["task_id"] == "task_001"
    assert d["plan_id"] == "plan_abc"


def test_mcp_execution_result_fields():
    """MCPExecutionResult should have all expected fields."""
    result = MCPExecutionResult(
        success=True,
        message_id="msg_123",
        task_id="task_001",
    )
    assert result.success is True
    assert result.message_id == "msg_123"
    assert result.error is None
    assert result.retry_suggested is False
    assert result.task_id == "task_001"
