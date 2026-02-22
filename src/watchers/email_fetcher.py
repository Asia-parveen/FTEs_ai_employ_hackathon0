"""Email fetcher - retrieves emails from Gmail API."""

from dataclasses import dataclass
from datetime import datetime
import base64
import email
from email.header import decode_header
from typing import Iterator


@dataclass
class EmailMessage:
    """Represents a fetched email message."""

    id: str
    thread_id: str
    from_address: str
    subject: str
    date: datetime
    body: str
    snippet: str
    labels: list[str]

    def to_dict(self) -> dict:
        """Convert to dictionary for serialization."""
        return {
            "id": self.id,
            "thread_id": self.thread_id,
            "from": self.from_address,
            "subject": self.subject,
            "date": self.date.isoformat(),
            "body": self.body,
            "snippet": self.snippet,
            "labels": self.labels,
        }


class EmailFetcher:
    """Fetches emails from Gmail API."""

    # Maximum body length before truncation (10KB)
    MAX_BODY_LENGTH = 10 * 1024

    def __init__(self, gmail_service):
        """
        Initialize the email fetcher.

        Args:
            gmail_service: Authenticated Gmail API service object
        """
        self.service = gmail_service

    def list_messages(
        self,
        query: str = "is:inbox",
        max_results: int = 100,
    ) -> list[dict]:
        """
        List message IDs matching the query.

        Args:
            query: Gmail search query (default: inbox messages)
            max_results: Maximum number of results to return

        Returns:
            List of message metadata dicts with 'id' and 'threadId'
        """
        try:
            results = (
                self.service.users()
                .messages()
                .list(userId="me", q=query, maxResults=max_results)
                .execute()
            )
            return results.get("messages", [])
        except Exception as e:
            raise RuntimeError(f"Failed to list messages: {e}")

    def get_message(self, message_id: str) -> EmailMessage:
        """
        Get full message details by ID.

        Args:
            message_id: Gmail message ID

        Returns:
            EmailMessage object with parsed content
        """
        try:
            msg = (
                self.service.users()
                .messages()
                .get(userId="me", id=message_id, format="full")
                .execute()
            )
            return self._parse_message(msg)
        except Exception as e:
            raise RuntimeError(f"Failed to get message {message_id}: {e}")

    def fetch_new_messages(
        self,
        query: str = "is:inbox",
        max_results: int = 50,
    ) -> Iterator[EmailMessage]:
        """
        Fetch new messages matching query.

        Args:
            query: Gmail search query
            max_results: Maximum messages to fetch

        Yields:
            EmailMessage objects
        """
        message_list = self.list_messages(query=query, max_results=max_results)

        for msg_meta in message_list:
            try:
                yield self.get_message(msg_meta["id"])
            except Exception as e:
                # Log error but continue with other messages
                print(f"Warning: Failed to fetch message {msg_meta['id']}: {e}")
                continue

    def _parse_message(self, msg: dict) -> EmailMessage:
        """Parse Gmail API message into EmailMessage."""
        headers = {h["name"].lower(): h["value"] for h in msg["payload"].get("headers", [])}

        # Parse from address
        from_address = headers.get("from", "Unknown")

        # Parse subject
        subject = headers.get("subject", "(No Subject)")

        # Parse date
        date_str = headers.get("date", "")
        date = self._parse_date(date_str)

        # Get body
        body = self._extract_body(msg["payload"])

        # Truncate if too long
        if len(body) > self.MAX_BODY_LENGTH:
            body = body[: self.MAX_BODY_LENGTH] + "\n\n[truncated - original message exceeded 10KB]"

        return EmailMessage(
            id=msg["id"],
            thread_id=msg["threadId"],
            from_address=from_address,
            subject=subject,
            date=date,
            body=body,
            snippet=msg.get("snippet", ""),
            labels=msg.get("labelIds", []),
        )

    def _parse_date(self, date_str: str) -> datetime:
        """Parse email date string to datetime."""
        if not date_str:
            return datetime.now()

        # Try common formats
        formats = [
            "%a, %d %b %Y %H:%M:%S %z",
            "%a, %d %b %Y %H:%M:%S %Z",
            "%d %b %Y %H:%M:%S %z",
            "%a, %d %b %Y %H:%M:%S",
        ]

        # Remove timezone name in parentheses if present
        if "(" in date_str:
            date_str = date_str[: date_str.index("(")].strip()

        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue

        # Fallback to now
        return datetime.now()

    def _extract_body(self, payload: dict) -> str:
        """Extract plain text body from message payload."""
        body_text = ""

        if "body" in payload and payload["body"].get("data"):
            # Simple message with body
            body_text = self._decode_body(payload["body"]["data"])
        elif "parts" in payload:
            # Multipart message
            body_text = self._extract_from_parts(payload["parts"])

        return body_text.strip()

    def _extract_from_parts(self, parts: list) -> str:
        """Recursively extract text from message parts."""
        text_parts = []

        for part in parts:
            mime_type = part.get("mimeType", "")

            if mime_type == "text/plain":
                if part.get("body", {}).get("data"):
                    text_parts.append(self._decode_body(part["body"]["data"]))
            elif mime_type.startswith("multipart/"):
                if "parts" in part:
                    text_parts.append(self._extract_from_parts(part["parts"]))

        return "\n".join(text_parts)

    def _decode_body(self, data: str) -> str:
        """Decode base64url encoded body data."""
        try:
            decoded = base64.urlsafe_b64decode(data)
            return decoded.decode("utf-8", errors="replace")
        except Exception:
            return ""
