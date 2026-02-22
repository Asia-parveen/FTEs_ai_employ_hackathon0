"""Unit tests for Client Communications Module - TASK-008

Tests the full communication lifecycle including:
- Communication creation and categorization
- Email integration and response generation
- Escalation handling
- Vault persistence
"""

import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, patch
import pytest

from src.models.communication import (
    Communication,
    Channel,
    Direction,
    CommCategory,
    CommPriority,
    CommStatus
)
from src.communications.communication_service import CommunicationService
from src.communications.email_sender import EmailSender, EmailConfig
from src.communications.email_processor import EmailProcessor
from src.watchers.email_fetcher import EmailMessage


def test_communication_creation():
    """Test basic communication creation and validation."""
    comm = Communication(
        client_id="test-client-123",
        channel=Channel.EMAIL,
        direction=Direction.INBOUND,
        category=CommCategory.GENERAL,
        subject="Test Subject",
        content="Test content for communication.",
    )

    # Validate communication
    errors = comm.validate()
    assert len(errors) == 0

    # Check default values
    assert comm.priority == CommPriority.NORMAL
    assert comm.status == CommStatus.RECEIVED
    assert comm.communication_id.startswith("COMM-")


def test_communication_categorization():
    """Test automatic categorization of communications."""
    # Create a communication service to test categorization
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        # Test complaint categorization
        complaint_comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Complaint about service",
            content="I am very unhappy with your terrible service!",
        )
        assert complaint_comm.category == CommCategory.COMPLAINT
        assert complaint_comm.priority == CommPriority.HIGH  # Complaints get high priority

        # Test support categorization
        support_comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Help with issue",
            content="I have a problem with my account that needs fixing.",
        )
        assert support_comm.category == CommCategory.SUPPORT

        # Test sales categorization
        sales_comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Pricing inquiry",
            content="Can you send me pricing information?",
        )
        assert sales_comm.category == CommCategory.SALES


def test_communication_prioritization():
    """Test automatic prioritization of communications."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        # Test urgent priority based on keywords
        urgent_comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="URGENT: Critical issue",
            content="This is extremely urgent and needs immediate attention!",
        )
        assert urgent_comm.priority == CommPriority.URGENT

        # Test complaint gets high priority
        complaint_comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Feedback",
            content="I want to file a complaint about this service.",
        )
        assert complaint_comm.priority == CommPriority.HIGH


def test_communication_status_transitions():
    """Test communication status transitions."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Test communication",
            content="Test content",
        )

        # Initially should be PENDING after receive
        assert comm.status == CommStatus.PENDING

        # Assign should move to IN_PROGRESS
        assigned_comm = service.assign(comm.communication_id, "agent-123")
        assert assigned_comm.status == CommStatus.IN_PROGRESS

        # Complete should move to COMPLETED
        completed_comm = service.complete(comm.communication_id, "Response content")
        assert completed_comm.status == CommStatus.COMPLETED


def test_communication_escalation():
    """Test communication escalation."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Complaint",
            content="I am very unhappy with your service!",
        )

        # Complaints should be auto-escalated
        assert comm.status == CommStatus.ESCALATED
        assert comm.escalation_level == 1

        # Manual escalation should increase level
        escalated_comm = service.escalate(comm.communication_id, "Additional concerns")
        assert escalated_comm.escalation_level == 2
        assert escalated_comm.status == CommStatus.ESCALATED


def test_response_generation():
    """Test response generation for different categories."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Support request",
            content="I need help with my account.",
        )

        response = service.generate_response(comm.communication_id, "John Doe")
        assert "John Doe" in response
        assert comm.communication_id in response
        assert "Support" in response


@patch('smtplib.SMTP')
def test_email_sender(mock_smtp):
    """Test email sender functionality."""
    # Mock SMTP connection
    mock_server = Mock()
    mock_smtp.return_value.__enter__.return_value = mock_server

    config = EmailConfig(
        smtp_host="smtp.test.com",
        smtp_port=587,
        smtp_username="test@test.com",
        smtp_password="password",
        email_from_address="test@test.com"
    )

    sender = EmailSender(config=config)

    success = sender.send_email(
        to_address="recipient@example.com",
        subject="Test Email",
        body="This is a test email."
    )

    assert success is True
    mock_server.starttls.assert_called_once()
    mock_server.login.assert_called_once_with("test@test.com", "password")


def test_email_processor():
    """Test email processing functionality."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)
        processor = EmailProcessor(communication_service=service)

        # Create a mock email message
        email_msg = EmailMessage(
            id="test-email-id",
            thread_id="test-thread-id",
            from_address="customer@example.com",
            subject="Test Subject",
            date="2023-01-01T10:00:00",
            body="This is a test email body.",
            snippet="Test email snippet",
            labels=["INBOX"]
        )

        # Process the email
        comm_id = processor.process_incoming_email(email_msg)

        assert comm_id is not None
        assert comm_id.startswith("COMM-")

        # Verify the communication was created
        comm = service.get_communication(comm_id)
        assert comm is not None
        assert comm.subject == "Test Subject"
        assert comm.content == "This is a test email body."
        assert comm.client_id == "customer@example.com"


def test_vault_persistence():
    """Test that communications are properly saved to vault."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        # Create a communication
        comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Persistence Test",
            content="Testing vault persistence.",
        )

        # Verify it can be retrieved from vault
        retrieved = service.get_communication(comm.communication_id)
        assert retrieved is not None
        assert retrieved.communication_id == comm.communication_id
        assert retrieved.subject == "Persistence Test"

        # Verify it appears in the list
        all_comms = service.list_communications()
        assert len(all_comms) == 1
        assert all_comms[0].communication_id == comm.communication_id


def test_communication_statistics():
    """Test communication statistics functionality."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)
        service = CommunicationService(vault_path=vault_path)

        # Create several communications
        service.receive_communication(
            client_id="client-1",
            channel=Channel.EMAIL,
            subject="First communication",
            content="Content 1",
        )

        service.receive_communication(
            client_id="client-2",
            channel=Channel.EMAIL,
            subject="Second communication",
            content="Content 2",
        )

        # Get statistics
        stats = service.get_stats()

        # At least one communication should be in PENDING status
        pending_count = stats.get("pending", 0)
        assert pending_count >= 1


if __name__ == "__main__":
    # Run tests
    test_communication_creation()
    test_communication_categorization()
    test_communication_prioritization()
    test_communication_status_transitions()
    test_communication_escalation()
    test_response_generation()
    test_email_processor()
    test_vault_persistence()
    test_communication_statistics()
    print("All tests passed!")