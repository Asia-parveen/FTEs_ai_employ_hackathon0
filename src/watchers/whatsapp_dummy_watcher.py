"""Dummy WhatsApp watcher for Silver tier testing.

This module provides simulated WhatsApp message monitoring for testing
approval workflow without real WhatsApp integration.

NOTE: This is a DUMMY/SIMULATED watcher only - no real WhatsApp API usage."""

from pathlib import Path
from datetime import datetime
import json
import os
from typing import Optional

from .base_watcher import WatcherResult


class WhatsAppDummyWatcher:
    """Dummy WhatsApp watcher for test and simulation purposes."""

    def __init__(self, vault_path: Path):
        """Initialize dummy WhatsApp watcher.

        Args:
            vault_path: Path to vault root
        """
        self.vault_path = vault_path
        self.needs_action_dir = vault_path / "Needs_Action"
        self.processed_file = vault_path / ".processed_whatsapp.json"
        self.processed_messages = self._load_processed_messages()

        # Configuration
        self.enabled = os.getenv("WHATSAPP_DUMMY_ENABLED", "false").lower() == "true"
        self.frequency_seconds = int(os.getenv("WHATSAPP_DUMMY_FREQUENCY", "300"))  # 5 min default

    def _load_processed_messages(self) -> dict:
        """Load processed messages tracking file."""
        if self.processed_file.exists():
            try:
                return json.loads(self.processed_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save_processed_messages(self):
        """Save processed messages tracking file."""
        try:
            self.processed_file.write_text(
                json.dumps(self.processed_messages, indent=2), encoding="utf-8"
            )
        except OSError:
            pass  # Silently fail - it's a test system

    def _generate_dummy_message(self, message_type: str = "simple") -> dict:
        """Generate a dummy WhatsApp message for testing.

        Args:
            message_type: Type of message ("simple" or "sensitive")

        Returns:
            Dictionary with message content
        """
        timestamp = datetime.now().isoformat()
        message_id = f"whatsapp_test_{int(datetime.now().timestamp())}"

        if message_type == "sensitive":
            return {
                "id": message_id,
                "from": "+15557654321",
                "timestamp": timestamp,
                "type": "sensitive",
                "subject": "Please send confidential financial report",
                "body": "Hi, can you email me the confidential financial report for Q4 2025? "
                       "Include salary information and revenue projections.",
                "sensitive_keywords": ["confidential", "financial", "salary", "report"],
            }
        else:
            # Simple message
            return {
                "id": message_id,
                "from": "+15551234567",
                "timestamp": timestamp,
                "type": "simple",
                "subject": "Simple test message",
                "body": "Hi, please send me the meeting notes from yesterday.",
                "sensitive_keywords": [],
            }

    def _message_to_task_file(self, message: dict) -> str:
        """Convert a WhatsApp message to task file content."""
        timestamp = message["timestamp"]
        if isinstance(timestamp, datetime):
            timestamp_str = timestamp.isoformat()
        else:
            timestamp_str = timestamp

        task_content = f"""---
source: whatsapp
date: {timestamp_str}
from: {message['from']}
subject: {message['subject']}
---

## Content
{message['body']}

**Status**: {'Sensitive task (requires approval)' if message['type'] == 'sensitive' else 'Simple task'}
"""
        return task_content

    def check_for_messages(self) -> WatcherResult:
        """Simulate checking for WhatsApp messages.

        This is a DUMMY implementation that creates test messages
        for approval workflow testing.

        Returns:
            WatcherResult with dummy message info
        """
        if not self.enabled:
            return WatcherResult(
                source="whatsapp_dummy",
                messages_found=0,
                tasks_created=0,
                skipped_duplicates=0,
                errors=[],
            )

        # Create dummy messages for testing
        messages = []
        tasks_created = 0
        skipped_duplicates = 0

        # Generate one simple and one sensitive message for testing
        dummy_messages = [
            self._generate_dummy_message("simple"),
            self._generate_dummy_message("sensitive"),
        ]

        for message in dummy_messages:
            # Check if already processed
            if message["id"] in self.processed_messages:
                skipped_duplicates += 1
                continue

            # Generate task file
            task_content = self._message_to_task_file(message)
            task_filename = f"whatsapp_{message['id']}.md"
            task_path = self.needs_action_dir / task_filename

            try:
                # Write task file
                task_path.write_text(task_content, encoding="utf-8")

                # Mark as processed
                self.processed_messages[message["id"]] = {
                    "processed_at": datetime.now().isoformat(),
                    "message_type": message["type"],
                    "task_file": task_filename,
                }

                messages.append(message)
                tasks_created += 1

            except OSError as e:
                # Log error but continue with other messages
                pass

        # Save processed messages
        self._save_processed_messages()

        return WatcherResult(
            source="whatsapp_dummy",
            messages_found=len(dummy_messages),
            tasks_created=tasks_created,
            skipped_duplicates=skipped_duplicates,
            errors=[],
        )

    def run_once(self) -> WatcherResult:
        """Run one check cycle for dummy WhatsApp messages."""
        return self.check_for_messages()


def whatsapp_dummy_watcher() -> WhatsAppDummyWatcher:
    """Factory function for WhatsApp dummy watcher."""
    # Import here to avoid circular imports
    from src.config import load_config

    try:
        config = load_config()
        vault_path = config.vault_path
    except Exception:
        # Fallback to current directory
        vault_path = Path.cwd() / "vault"

    return WhatsAppDummyWatcher(vault_path)


def run_whatsapp_dummy_watcher(vault_path: Path) -> WatcherResult:
    """Run WhatsApp dummy watcher for a specific vault."""
    watcher = WhatsAppDummyWatcher(vault_path)
    return watcher.run_once()