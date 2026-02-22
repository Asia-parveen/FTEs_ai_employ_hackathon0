"""Email sender for Client Communications Module - TASK-008

Implements SMTP-based email sending functionality that integrates
with the CommunicationService to send generated responses.
"""

import smtplib
import os
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
from pathlib import Path
from typing import Optional, List
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)


@dataclass
class EmailConfig:
    """Configuration for email sending."""
    smtp_host: str = os.getenv("SMTP_HOST", "localhost")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    email_from_address: str = os.getenv("EMAIL_FROM_ADDRESS", "noreply@example.com")
    use_tls: bool = True


class EmailSender:
    """Handles sending emails via SMTP."""

    def __init__(self, config: Optional[EmailConfig] = None):
        """Initialize the email sender with configuration."""
        self.config = config or EmailConfig()
        self._validate_config()

    def _validate_config(self) -> None:
        """Validate that required configuration is present."""
        # Only validate if we have actual values - allow empty for testing
        if self.config.smtp_username and not self.config.smtp_password:
            raise ValueError("SMTP_PASSWORD environment variable is required when SMTP_USERNAME is set")
        if self.config.smtp_password and not self.config.smtp_username:
            raise ValueError("SMTP_USERNAME environment variable is required when SMTP_PASSWORD is set")

    def send_email(
        self,
        to_address: str,
        subject: str,
        body: str,
        cc_addresses: Optional[List[str]] = None,
        bcc_addresses: Optional[List[str]] = None,
        attachments: Optional[List[Path]] = None,
        is_html: bool = False
    ) -> bool:
        """Send an email via SMTP.

        Args:
            to_address: Recipient email address
            subject: Email subject
            body: Email body content
            cc_addresses: CC recipients (optional)
            bcc_addresses: BCC recipients (optional)
            attachments: File paths to attach (optional)
            is_html: Whether the body is HTML content

        Returns:
            True if email was sent successfully, False otherwise
        """
        # Check if we have required configuration
        if not self.config.smtp_username or not self.config.smtp_password or not self.config.smtp_host:
            logger.warning("Email configuration not set, skipping email send (would send to: {})".format(to_address))
            return False

        try:
            # Create message
            msg = MIMEMultipart('alternative')
            msg['Subject'] = subject
            msg['From'] = self.config.email_from_address
            msg['To'] = to_address

            if cc_addresses:
                msg['Cc'] = ', '.join(cc_addresses)

            # Add body
            body_part = MIMEText(body, 'html' if is_html else 'plain')
            msg.attach(body_part)

            # Add attachments if any
            if attachments:
                for attachment_path in attachments:
                    if attachment_path.exists():
                        with open(attachment_path, 'rb') as attachment:
                            part = MIMEBase('application', 'octet-stream')
                            part.set_payload(attachment.read())
                            encoders.encode_base64(part)
                            part.add_header(
                                'Content-Disposition',
                                f'attachment; filename= {attachment_path.name}'
                            )
                            msg.attach(part)
                    else:
                        logger.warning(f"Attachment not found: {attachment_path}")

            # Prepare recipient list
            all_recipients = [to_address]
            if cc_addresses:
                all_recipients.extend(cc_addresses)
            if bcc_addresses:
                all_recipients.extend(bcc_addresses)

            # Send email
            with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port) as server:
                if self.config.use_tls:
                    server.starttls()

                server.login(self.config.smtp_username, self.config.smtp_password)

                server.send_message(msg, to_addrs=all_recipients)

            logger.info(f"Email sent successfully to {to_address}")
            return True

        except smtplib.SMTPException as e:
            logger.error(f"SMTP error sending email to {to_address}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error sending email to {to_address}: {e}")
            return False

    def send_communication_response(
        self,
        to_address: str,
        subject: str,
        body: str,
        communication_id: str,
        client_name: str = "Valued Customer"
    ) -> bool:
        """Send a communication response with tracking information.

        Args:
            to_address: Recipient email address
            subject: Email subject
            body: Email body content
            communication_id: ID of the communication being responded to
            client_name: Name of the client

        Returns:
            True if email was sent successfully, False otherwise
        """
        # Add communication tracking header to body
        tracking_body = f"{body}\n\n---\nCommunication ID: {communication_id}\nSent to: {client_name}\n"

        return self.send_email(
            to_address=to_address,
            subject=subject,
            body=tracking_body,
            is_html=False  # Using plain text for now
        )


def get_default_email_sender() -> EmailSender:
    """Get a configured email sender instance using environment variables."""
    config = EmailConfig()
    return EmailSender(config)


if __name__ == "__main__":
    # Example usage
    sender = get_default_email_sender()

    # Example: Send a test email
    success = sender.send_email(
        to_address="test@example.com",
        subject="Test Email",
        body="This is a test email from the Gold Tier AI Employee system."
    )

    print(f"Email sent successfully: {success}")