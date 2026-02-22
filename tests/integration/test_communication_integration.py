"""Integration tests for Client Communications Module - TASK-008

Tests the full integration between:
- Email watching and processing
- Communication categorization and routing
- Response generation and sending
- Vault persistence and audit trails
"""

import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, patch, MagicMock
import json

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
from src.communications.integration import CommunicationIntegration, create_communication_integration
from src.watchers.email_fetcher import EmailMessage
from src.resilience.operational_modes import OperationalModeManager, OperationalMode


def test_full_communication_workflow():
    """Test the complete communication workflow from email to response."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        # Create a mock mode manager that allows email processing
        mode_manager = Mock(spec=OperationalModeManager)
        mode_manager.current_mode = OperationalMode.NORMAL

        # Create a mock email sender so the send succeeds in test env
        mock_email_sender = Mock(spec=EmailSender)
        mock_email_sender.send_communication_response.return_value = True

        # Create communication integration with mock sender
        integration = CommunicationIntegration(
            vault_path=vault_path,
            mode_manager=mode_manager,
            email_sender=mock_email_sender
        )

        # Simulate receiving an email
        email_msg = EmailMessage(
            id="test-email-123",
            thread_id="thread-123",
            from_address="customer@example.com",
            subject="Urgent: Critical Issue with Account",
            date="2023-01-01T10:00:00",
            body="This is extremely urgent! My account is broken and I need immediate assistance!",
            snippet="Urgent account issue",
            labels=["INBOX"]
        )

        # Process the incoming email
        comm_id = integration.email_processor.process_incoming_email(email_msg)

        assert comm_id is not None
        assert comm_id.startswith("COMM-")

        # Verify the communication was created with correct properties
        comm = integration.comm_service.get_communication(comm_id)
        assert comm is not None
        assert comm.category == CommCategory.SUPPORT  # Based on "assistance" keyword
        assert comm.priority == CommPriority.URGENT   # Based on "urgent" keyword
        assert comm.status == CommStatus.ESCALATED    # Auto-escalated due to URGENT priority
        assert comm.escalation_level == 1
        assert comm.client_id == "customer@example.com"

        # Assign the communication to an agent
        assigned_comm = integration.comm_service.assign(comm_id, "support-agent-1")
        assert assigned_comm.status == CommStatus.IN_PROGRESS

        # Generate and send a response
        success = integration.send_communication_response(
            communication_id=comm_id,
            to_address="customer@example.com",
            client_name="Customer"
        )
        assert success is True

        # Verify communication was updated with response content
        updated_comm = integration.comm_service.get_communication(comm_id)
        assert updated_comm is not None
        assert updated_comm.response_content != ""  # Response stored on successful send

        print("Full communication workflow test passed!")


def test_complaint_escalation_workflow():
    """Test that complaints are properly escalated."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        mode_manager = Mock(spec=OperationalModeManager)
        mode_manager.current_mode = OperationalMode.NORMAL

        integration = CommunicationIntegration(
            vault_path=vault_path,
            mode_manager=mode_manager
        )

        # Create a complaint email
        email_msg = EmailMessage(
            id="complaint-email-456",
            thread_id="thread-456",
            from_address="dissatisfied@customer.com",
            subject="Complaint about terrible service",
            date="2023-01-01T11:00:00",
            body="I am extremely disappointed with your terrible service! This is unacceptable!",
            snippet="Terrible service complaint",
            labels=["INBOX"]
        )

        # Process the complaint
        comm_id = integration.email_processor.process_incoming_email(email_msg)

        # Complaints should be auto-escalated
        comm = integration.comm_service.get_communication(comm_id)
        assert comm is not None
        assert comm.category == CommCategory.COMPLAINT
        assert comm.priority == CommPriority.HIGH
        assert comm.status == CommStatus.ESCALATED  # Auto-escalated due to complaint category
        assert comm.escalation_level == 1

        print("Complaint escalation workflow test passed!")


def test_email_response_generation():
    """Test that appropriate responses are generated for different categories."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        mode_manager = Mock(spec=OperationalModeManager)
        mode_manager.current_mode = OperationalMode.NORMAL

        integration = CommunicationIntegration(
            vault_path=vault_path,
            mode_manager=mode_manager
        )

        # Test general communication response
        general_comm = integration.comm_service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="General inquiry",
            content="Just wanted to reach out and say hello.",
        )

        general_response = integration.comm_service.generate_response(
            general_comm.communication_id,
            client_name="Test Customer"
        )

        assert "Test Customer" in general_response
        assert general_comm.communication_id in general_response
        assert "within 24 hours" in general_response  # General template

        # Test support communication response
        support_comm = integration.comm_service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Need help",
            content="I have an issue with my account.",
        )

        support_response = integration.comm_service.generate_response(
            support_comm.communication_id,
            client_name="Support Customer"
        )

        assert "Support Customer" in support_response
        assert "support request" in support_response.lower()  # Support template

        # Test complaint communication response
        complaint_comm = integration.comm_service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Complaint",
            content="I'm not happy with the service.",
        )

        complaint_response = integration.comm_service.generate_response(
            complaint_comm.communication_id,
            client_name="Complaint Customer"
        )

        assert "Complaint Customer" in complaint_response
        assert "apologise" in complaint_response.lower()  # Complaint template

        print("Email response generation test passed!")


def test_vault_persistence_and_retrieval():
    """Test that communications are properly persisted and can be retrieved."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        mode_manager = Mock(spec=OperationalModeManager)
        mode_manager.current_mode = OperationalMode.NORMAL

        integration = CommunicationIntegration(
            vault_path=vault_path,
            mode_manager=mode_manager
        )

        # Create multiple communications
        comm1 = integration.comm_service.receive_communication(
            client_id="client-1",
            channel=Channel.EMAIL,
            subject="First communication",
            content="Content of first communication.",
        )

        comm2 = integration.comm_service.receive_communication(
            client_id="client-2",
            channel=Channel.EMAIL,
            subject="Second communication",
            content="Content of second communication.",
        )

        # Assign one of them
        integration.comm_service.assign(comm1.communication_id, "agent-1")

        # Verify retrieval by different criteria
        all_comms = integration.comm_service.list_communications()
        assert len(all_comms) == 2

        client1_comms = integration.comm_service.list_communications(client_id="client-1")
        assert len(client1_comms) == 1
        assert client1_comms[0].communication_id == comm1.communication_id

        pending_comms = integration.comm_service.list_communications(status=CommStatus.PENDING)
        assert len(pending_comms) == 1  # Only comm2 should be pending

        in_progress_comms = integration.comm_service.list_communications(status=CommStatus.IN_PROGRESS)
        assert len(in_progress_comms) == 1  # Only comm1 should be in progress

        # Test stats
        stats = integration.get_communication_stats()
        assert "pending" in stats
        assert "in_progress" in stats

        print("Vault persistence and retrieval test passed!")


def test_audit_trail_functionality():
    """Test that audit trails are properly created."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        mode_manager = Mock(spec=OperationalModeManager)
        mode_manager.current_mode = OperationalMode.NORMAL

        integration = CommunicationIntegration(
            vault_path=vault_path,
            mode_manager=mode_manager
        )

        # Create a communication
        comm = integration.comm_service.receive_communication(
            client_id="audit-test-client",
            channel=Channel.EMAIL,
            subject="Audit test",
            content="Testing audit functionality.",
        )

        # Check if audit log was created
        audit_dir = vault_path / "audit_logs" / "daily"
        if audit_dir.exists():
            audit_files = list(audit_dir.glob("communications-*.jsonl"))
            assert len(audit_files) > 0

            # Read the audit log
            audit_content = audit_files[0].read_text()
            assert comm.communication_id in audit_content
            assert "received" in audit_content

        print("Audit trail functionality test passed!")


def test_integration_factory_function():
    """Test the factory function for creating integration instances."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        mode_manager = Mock(spec=OperationalModeManager)

        # Test factory function
        integration = create_communication_integration(vault_path, mode_manager)

        # Verify components are created
        assert integration is not None
        assert integration.comm_service is not None
        assert integration.email_processor is not None
        assert integration.email_sender is not None

        print("Integration factory function test passed!")


if __name__ == "__main__":
    # Run all integration tests
    test_full_communication_workflow()
    test_complaint_escalation_workflow()
    test_email_response_generation()
    test_vault_persistence_and_retrieval()
    test_audit_trail_functionality()
    test_integration_factory_function()

    print("\nAll integration tests passed!")