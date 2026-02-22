"""Email processor for Client Communications Module - TASK-008

Integrates email watching functionality with the CommunicationService
to automatically process incoming emails and create communication records.
"""

import logging
import re
from pathlib import Path
from typing import Optional
from datetime import datetime

from src.communications.communication_service import CommunicationService
from src.models.communication import Channel, Direction, CommCategory
from src.watchers.email_fetcher import EmailMessage


logger = logging.getLogger(__name__)


class EmailProcessor:
    """Processes incoming emails and creates communication records."""

    def __init__(
        self,
        communication_service: CommunicationService,
    ):
        self.comm_service = communication_service
        self._email_pattern = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'

    def process_incoming_email(self, email_msg: EmailMessage) -> Optional[str]:
        """Process an incoming email and create a communication record.

        Args:
            email_msg: The incoming email message to process

        Returns:
            Communication ID if created successfully, None otherwise
        """
        try:
            # Extract client information from email - using email as client identifier for now
            client_id = self._extract_client_id_from_email(email_msg.from_address)

            # Create communication record
            comm = self.comm_service.receive_communication(
                client_id=client_id or "unknown",
                channel=Channel.EMAIL,
                subject=email_msg.subject,
                content=email_msg.body,
                direction=Direction.INBOUND,
            )

            logger.info(f"Created communication {comm.communication_id} from email: {email_msg.subject}")
            return comm.communication_id

        except Exception as e:
            logger.error(f"Error processing incoming email: {e}")
            return None

    def _extract_client_id_from_email(self, email_address: str) -> Optional[str]:
        """Extract client ID from email address.

        Args:
            email_address: The email address to extract client ID from

        Returns:
            Client ID if found, None otherwise
        """
        # For now, we'll just use the email address as the client identifier
        # In a real system, this would look up in a client database
        if re.match(self._email_pattern, email_address):
            return email_address.lower().strip()
        return None

    def process_outbound_email_request(
        self,
        client_id: str,
        subject: str,
        body: str,
        to_address: str,
        category: CommCategory = CommCategory.GENERAL
    ) -> Optional[str]:
        """Process a request to send an outbound email.

        Args:
            client_id: ID of the client to send email to
            subject: Subject of the email
            body: Body content of the email
            to_address: Email address to send to
            category: Category of the communication

        Returns:
            Communication ID if created successfully, None otherwise
        """
        try:
            # Create outbound communication record
            comm = self.comm_service.receive_communication(
                client_id=client_id,
                channel=Channel.EMAIL,
                subject=subject,
                content=body,
                direction=Direction.OUTBOUND,
                category=category,
            )

            # Send the email
            success = self.comm_service.send_response_email(
                communication_id=comm.communication_id,
                to_address=to_address,
                client_name=client_id  # Use client_id as placeholder for client name
            )

            if success:
                logger.info(f"Outbound email sent successfully: {comm.communication_id}")
                return comm.communication_id
            else:
                logger.error(f"Failed to send outbound email: {comm.communication_id}")
                return None

        except Exception as e:
            logger.error(f"Error processing outbound email request: {e}")
            return None


def create_email_processor_from_services(
    vault_path: Path,
    mode_manager=None,
    email_sender=None
) -> EmailProcessor:
    """Factory function to create an EmailProcessor with all required services.

    Args:
        vault_path: Path to the vault directory
        mode_manager: Operational mode manager (optional)
        email_sender: Email sender instance (optional)

    Returns:
        Configured EmailProcessor instance
    """
    comm_service = CommunicationService(
        vault_path=vault_path,
        mode_manager=mode_manager,
        email_sender=email_sender
    )

    return EmailProcessor(
        communication_service=comm_service,
    )