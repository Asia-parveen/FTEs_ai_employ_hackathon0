"""Integration module for Client Communications Module - TASK-008

Provides the main interface for integrating email watching with
communication processing and response generation.
"""

import logging
from pathlib import Path
from typing import Optional

from src.communications.communication_service import CommunicationService
from src.communications.email_processor import EmailProcessor, create_email_processor_from_services
from src.communications.email_sender import EmailSender, get_default_email_sender
from src.watchers.email_watcher import EmailWatcher, WatcherResult
from src.resilience.operational_modes import OperationalModeManager


logger = logging.getLogger(__name__)


class CommunicationIntegration:
    """Main integration class for email communications."""

    def __init__(
        self,
        vault_path: Path,
        mode_manager: Optional['OperationalModeManager'] = None,
        communication_service: Optional[CommunicationService] = None,
        email_processor: Optional[EmailProcessor] = None,
        email_sender: Optional[EmailSender] = None,
    ):
        self.vault_path = vault_path
        self.mode_manager = mode_manager

        # Initialize services if not provided
        self.email_sender = email_sender or get_default_email_sender()
        self.comm_service = communication_service or CommunicationService(
            vault_path=vault_path,
            mode_manager=mode_manager,
            email_sender=self.email_sender
        )
        self.email_processor = email_processor or create_email_processor_from_services(
            vault_path=vault_path,
            mode_manager=mode_manager,
            email_sender=self.email_sender
        )

    def process_incoming_emails(
        self,
        credentials_path: str,
        token_path: str,
        query: str = "is:inbox",
        max_emails: int = 50,
    ) -> WatcherResult:
        """Process incoming emails from Gmail inbox.

        Args:
            credentials_path: Path to Gmail credentials.json
            token_path: Path to OAuth token.json
            query: Gmail search query
            max_emails: Maximum emails to process

        Returns:
            WatcherResult with processing statistics
        """
        try:
            # Check if email processing is allowed in current mode
            if self.mode_manager:
                from src.resilience.operational_modes import Capability
                self.mode_manager.require_capability(Capability.PROCESS_EMAILS)

            # Create email watcher
            watcher = EmailWatcher(
                vault_path=self.vault_path,
                credentials_path=credentials_path,
                token_path=token_path,
            )

            # Run the watcher to get new emails
            result = watcher.run(query=query, max_emails=max_emails)

            # Process any new emails that were found
            for email_file in result.created_files:
                # In a real implementation, we'd read the email content from the created file
                # For now, we'll simulate processing based on the watcher results
                pass

            logger.info(f"Email processing completed: {result.emails_found} found, {result.tasks_created} processed")
            return result

        except Exception as e:
            logger.error(f"Error processing incoming emails: {e}")
            # Create a result with error
            error_result = WatcherResult(
                emails_found=0,
                tasks_created=0,
                skipped_duplicates=0,
                errors=[str(e)],
                created_files=[],
            )
            return error_result

    def send_communication_response(
        self,
        communication_id: str,
        to_address: str,
        client_name: str = "Valued Customer",
        subject_prefix: str = "",
    ) -> bool:
        """Send a response to a communication via email.

        Args:
            communication_id: ID of the communication to respond to
            to_address: Email address to send the response to
            client_name: Name of the client for personalization
            subject_prefix: Optional prefix for the email subject

        Returns:
            True if email was sent successfully, False otherwise
        """
        try:
            return self.comm_service.send_response_email(
                communication_id=communication_id,
                to_address=to_address,
                client_name=client_name,
                subject_prefix=subject_prefix,
            )
        except Exception as e:
            logger.error(f"Error sending communication response: {e}")
            return False

    def get_unprocessed_communications(self):
        """Get communications that need attention."""
        try:
            # Get pending and escalated communications
            from src.models.communication import CommStatus
            pending = self.comm_service.list_communications(status=CommStatus.PENDING)
            escalated = self.comm_service.list_communications(status=CommStatus.ESCALATED)
            return pending + escalated
        except Exception as e:
            logger.error(f"Error getting unprocessed communications: {e}")
            return []

    def get_communication_stats(self):
        """Get communication statistics."""
        try:
            return self.comm_service.get_stats()
        except Exception as e:
            logger.error(f"Error getting communication stats: {e}")
            return {}


def create_communication_integration(
    vault_path: Path,
    mode_manager: Optional[OperationalModeManager] = None
) -> CommunicationIntegration:
    """Factory function to create a CommunicationIntegration instance.

    Args:
        vault_path: Path to the vault directory
        mode_manager: Operational mode manager (optional)

    Returns:
        Configured CommunicationIntegration instance
    """
    return CommunicationIntegration(
        vault_path=vault_path,
        mode_manager=mode_manager,
    )