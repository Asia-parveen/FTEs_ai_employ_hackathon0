"""Core integration tests for Client Communications Module - TASK-008

Tests the core integration between:
- Communication service and email sender
- Communication categorization and routing
- Response generation and sending
- Vault persistence and audit trails
"""

import tempfile
import shutil
from pathlib import Path
from unittest.mock import Mock, patch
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
from src.watchers.email_fetcher import EmailMessage


def test_communication_service_with_email_sender():
    """Test communication service integrated with email sender."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        # Create a mock email sender that doesn't require real SMTP
        mock_email_sender = Mock(spec=EmailSender)
        mock_email_sender.send_communication_response.return_value = True

        # Create communication service with mock email sender
        service = CommunicationService(
            vault_path=vault_path,
            email_sender=mock_email_sender
        )

        # Create a communication
        comm = service.receive_communication(
            client_id="test-client",
            channel=Channel.EMAIL,
            subject="Test communication for integration",
            content="This is a test for integration.",
        )

        # Generate and send a response email
        success = service.send_response_email(
            communication_id=comm.communication_id,
            to_address="customer@example.com",
            client_name="Test Customer"
        )

        # Verify the email sender was called
        assert mock_email_sender.send_communication_response.called
        args, kwargs = mock_email_sender.send_communication_response.call_args
        assert kwargs['to_address'] == "customer@example.com"
        assert kwargs['communication_id'] == comm.communication_id
        assert kwargs['client_name'] == "Test Customer"

        print("Communication service with email sender integration test passed!")


def test_email_processor_with_communication_service():
    """Test email processor integrated with communication service."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        # Create communication service
        service = CommunicationService(vault_path=vault_path)

        # Create email processor with the service
        processor = EmailProcessor(communication_service=service)

        # Create a mock email message
        email_msg = EmailMessage(
            id="test-email-integration",
            thread_id="thread-integration",
            from_address="integration@customer.com",
            subject="Integration Test Email",
            date="2023-01-01T10:00:00",
            body="This is a test email for integration purposes.",
            snippet="Integration test email",
            labels=["INBOX"]
        )

        # Process the email
        comm_id = processor.process_incoming_email(email_msg)

        assert comm_id is not None
        assert comm_id.startswith("COMM-")

        # Verify the communication was created and can be retrieved
        comm = service.get_communication(comm_id)
        assert comm is not None
        assert comm.subject == "Integration Test Email"
        assert comm.content == "This is a test email for integration purposes."
        assert comm.client_id == "integration@customer.com"
        assert comm.direction == Direction.INBOUND

        print("Email processor with communication service integration test passed!")


def test_complete_communication_lifecycle():
    """Test the complete lifecycle of a communication."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        # Create services
        service = CommunicationService(vault_path=vault_path)

        # Step 1: Receive communication
        comm = service.receive_communication(
            client_id="lifecycle-client",
            channel=Channel.EMAIL,
            subject="Lifecycle Test",  # Removed "Urgent" to avoid auto-escalation
            content="This is a test for the complete lifecycle.",
        )

        assert comm is not None
        assert comm.category == CommCategory.GENERAL  # Will be categorized based on content
        assert comm.priority == CommPriority.LOW   # GENERAL category yields LOW priority without urgency keywords
        assert comm.status == CommStatus.PENDING      # Auto-transitioned from RECEIVED

        # Step 2: Assign to agent
        assigned_comm = service.assign(comm.communication_id, "support-agent-001")
        assert assigned_comm.status == CommStatus.IN_PROGRESS
        assert assigned_comm.assigned_to == "support-agent-001"

        # Step 3: Generate response
        response = service.generate_response(
            comm.communication_id,
            client_name="Lifecycle Customer"
        )
        assert "Lifecycle Customer" in response
        assert comm.communication_id in response

        # Step 4: Complete communication
        completed_comm = service.complete(
            comm.communication_id,
            response_content=response,
            satisfaction_score=5
        )
        assert completed_comm.status == CommStatus.COMPLETED
        assert completed_comm.response_content == response
        assert completed_comm.satisfaction_score == 5

        # Step 5: Verify persistence
        retrieved_comm = service.get_communication(comm.communication_id)
        assert retrieved_comm is not None
        assert retrieved_comm.status == CommStatus.COMPLETED
        assert retrieved_comm.response_content == response

        print("Complete communication lifecycle test passed!")


def test_complaint_handling_workflow():
    """Test the complete complaint handling workflow."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        service = CommunicationService(vault_path=vault_path)

        # Create a complaint communication
        complaint_comm = service.receive_communication(
            client_id="complaint-client",
            channel=Channel.EMAIL,
            subject="Serious Complaint",
            content="I am extremely unhappy with your service. This is a serious complaint!",
        )

        # Complaints should be auto-escalated
        assert complaint_comm.category == CommCategory.COMPLAINT
        assert complaint_comm.priority == CommPriority.HIGH
        assert complaint_comm.status == CommStatus.ESCALATED
        assert complaint_comm.escalation_level == 1

        # Try to assign it - should remain escalated
        assigned_complaint = service.assign(complaint_comm.communication_id, "senior-agent")
        assert assigned_complaint.status == CommStatus.IN_PROGRESS  # Assignment moves from ESCALATED to IN_PROGRESS

        # Verify it's still in the escalated list before assignment
        # After assignment, it should be in IN_PROGRESS, not ESCALATED
        escalated_list = service.list_communications(status=CommStatus.ESCALATED)
        in_progress_list = service.list_communications(status=CommStatus.IN_PROGRESS)

        # The complaint should now be in IN_PROGRESS after assignment
        assert len(escalated_list) == 0
        assert len(in_progress_list) >= 1

        print("Complaint handling workflow test passed!")


def test_multiple_communications_filtering():
    """Test filtering and listing multiple communications."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        service = CommunicationService(vault_path=vault_path)

        # Create multiple communications
        comm1 = service.receive_communication(
            client_id="client-a",
            channel=Channel.EMAIL,
            subject="General inquiry from A",
            content="General question.",
            category=CommCategory.GENERAL
        )

        comm2 = service.receive_communication(
            client_id="client-b",
            channel=Channel.EMAIL,
            subject="Support request from B",
            content="Need help with account.",
            category=CommCategory.SUPPORT
        )

        comm3 = service.receive_communication(
            client_id="client-a",  # Same client as comm1
            channel=Channel.EMAIL,
            subject="Another inquiry from A",
            content="Another question.",
            category=CommCategory.GENERAL
        )

        # Test listing all communications
        all_comms = service.list_communications()
        assert len(all_comms) == 3

        # Test filtering by client
        client_a_comms = service.list_communications(client_id="client-a")
        assert len(client_a_comms) == 2

        # Test filtering by category
        general_comms = service.list_communications(category=CommCategory.GENERAL)
        assert len(general_comms) == 2

        # Test filtering by status
        pending_comms = service.list_communications(status=CommStatus.PENDING)
        assert len(pending_comms) == 3

        # Assign one communication to change its status
        service.assign(comm1.communication_id, "agent-x")
        in_progress_comms = service.list_communications(status=CommStatus.IN_PROGRESS)
        pending_comms_after_assign = service.list_communications(status=CommStatus.PENDING)

        assert len(in_progress_comms) == 1
        assert len(pending_comms_after_assign) == 2

        print("Multiple communications filtering test passed!")


def test_audit_logging():
    """Test that audit logs are created for communication events."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vault_path = Path(temp_dir)

        service = CommunicationService(vault_path=vault_path)

        # Create a communication
        comm = service.receive_communication(
            client_id="audit-client",
            channel=Channel.EMAIL,
            subject="Audit test communication",
            content="Testing audit functionality.",
        )

        # Check if audit log was created for the "received" event
        audit_dir = vault_path / "audit_logs" / "daily"
        assert audit_dir.exists(), "Audit log directory should exist after receive"
        audit_files = list(audit_dir.glob("communications-*.jsonl"))
        assert len(audit_files) > 0, "At least one audit log file should exist"

        audit_content = audit_files[0].read_text()
        assert comm.communication_id in audit_content
        assert "received" in audit_content

        # Assign the communication (assign does not write audit log, only fires callback)
        assigned = service.assign(comm.communication_id, "auditor")
        assert assigned.status == CommStatus.IN_PROGRESS
        assert assigned.assigned_to == "auditor"

        # Complete the communication — this DOES write an audit log entry
        completed = service.complete(comm.communication_id, response_content="Done", satisfaction_score=5)
        assert completed.status == CommStatus.COMPLETED

        audit_content_after = audit_files[0].read_text()
        assert "completed" in audit_content_after

        print("Audit logging test passed!")


if __name__ == "__main__":
    # Run all core integration tests
    test_communication_service_with_email_sender()
    test_email_processor_with_communication_service()
    test_complete_communication_lifecycle()
    test_complaint_handling_workflow()
    test_multiple_communications_filtering()
    test_audit_logging()

    print("\nAll core integration tests passed!")