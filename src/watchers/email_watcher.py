"""Email watcher orchestrator - coordinates email detection and task creation."""

from pathlib import Path
from dataclasses import dataclass

from .gmail_auth import get_gmail_service, GmailAuthError
from .email_fetcher import EmailFetcher, EmailMessage
from .task_creator import create_task_from_email, write_task_file, TaskFile
from .dedup import load_tracker, save_tracker, DedupTracker, filter_new_emails
from ..logging.logger import DailyLogger, Severity


@dataclass
class WatcherResult:
    """Result of a watcher run."""

    emails_found: int
    tasks_created: int
    skipped_duplicates: int
    errors: list[str]
    created_files: list[str]

    @property
    def success(self) -> bool:
        """Check if run was successful (no fatal errors)."""
        return len(self.errors) == 0 or self.tasks_created > 0


class EmailWatcher:
    """Orchestrates email watching and task file creation."""

    def __init__(
        self,
        vault_path: str | Path,
        credentials_path: str | Path,
        token_path: str | Path,
        tracker_path: str | Path | None = None,
    ):
        """
        Initialize the email watcher.

        Args:
            vault_path: Path to Obsidian vault root
            credentials_path: Path to Gmail credentials.json
            token_path: Path to OAuth token.json
            tracker_path: Path to dedup tracker file (optional)
        """
        self.vault_path = Path(vault_path)
        self.credentials_path = Path(credentials_path)
        self.token_path = Path(token_path)
        self.tracker_path = tracker_path

        self._service = None
        self._fetcher = None
        self._tracker = None
        self._logger = DailyLogger(vault_path)

    def _ensure_authenticated(self):
        """Ensure Gmail service is authenticated."""
        if self._service is None:
            self._service = get_gmail_service(self.credentials_path, self.token_path)
            self._fetcher = EmailFetcher(self._service)

    def _ensure_tracker_loaded(self):
        """Ensure dedup tracker is loaded."""
        if self._tracker is None:
            self._tracker = load_tracker(self.tracker_path)

    def run(
        self,
        query: str = "is:inbox",
        max_emails: int = 50,
        dry_run: bool = False,
    ) -> WatcherResult:
        """
        Run the email watcher to detect new emails and create task files.

        Args:
            query: Gmail search query (default: inbox)
            max_emails: Maximum emails to process per run
            dry_run: If True, don't create files or update tracker

        Returns:
            WatcherResult with statistics
        """
        result = WatcherResult(
            emails_found=0,
            tasks_created=0,
            skipped_duplicates=0,
            errors=[],
            created_files=[],
        )

        # Authenticate with Gmail
        try:
            self._ensure_authenticated()
        except GmailAuthError as e:
            result.errors.append(f"Authentication failed: {e}")
            self._logger.log_error(
                error_type="Gmail Auth Error",
                context="Email watcher authentication",
                details=str(e),
                action_taken="Email check aborted",
                severity=Severity.ERROR,
            )
            return result

        # Load dedup tracker
        self._ensure_tracker_loaded()

        # Fetch email list
        try:
            messages = self._fetcher.list_messages(query=query, max_results=max_emails)
            result.emails_found = len(messages)
        except Exception as e:
            result.errors.append(f"Failed to list emails: {e}")
            self._logger.log_error(
                error_type="Gmail API Error",
                context="Fetching email list",
                details=str(e),
                action_taken="Email check aborted",
                severity=Severity.ERROR,
            )
            return result

        if not messages:
            return result

        # Filter out already-processed emails
        email_ids = [m["id"] for m in messages]
        new_ids = filter_new_emails(email_ids, self._tracker)
        result.skipped_duplicates = len(email_ids) - len(new_ids)

        if not new_ids:
            return result

        # Process each new email
        for email_id in new_ids:
            try:
                # Fetch full email
                email_msg = self._fetcher.get_message(email_id)

                # Create task file
                task = create_task_from_email(email_msg, self.vault_path)

                if not dry_run:
                    # Write to vault
                    file_path = write_task_file(task, self.vault_path)
                    result.created_files.append(str(file_path))

                    # Mark as processed
                    self._tracker.mark_processed(email_id)

                result.tasks_created += 1

            except Exception as e:
                result.errors.append(f"Failed to process email {email_id}: {e}")
                self._logger.log_error(
                    error_type="Email Processing Error",
                    context=f"Processing email {email_id}",
                    details=str(e),
                    action_taken="Email skipped, continuing",
                    severity=Severity.WARNING,
                )
                continue

        # Save tracker
        if not dry_run and result.tasks_created > 0:
            self._tracker.update_last_check()
            save_tracker(self._tracker, self.tracker_path)

        # Log email check summary
        self._logger.log_email_check(
            new_emails=result.emails_found,
            tasks_created=result.tasks_created,
            skipped=result.skipped_duplicates,
            errors=len(result.errors),
        )

        return result


def run_email_watcher(
    vault_path: str | Path,
    credentials_path: str | Path,
    token_path: str | Path,
    query: str = "is:inbox",
    max_emails: int = 50,
    dry_run: bool = False,
) -> WatcherResult:
    """
    Convenience function to run email watcher.

    Args:
        vault_path: Path to Obsidian vault
        credentials_path: Path to Gmail credentials.json
        token_path: Path to OAuth token.json
        query: Gmail search query
        max_emails: Maximum emails to process
        dry_run: If True, don't create files

    Returns:
        WatcherResult with statistics
    """
    watcher = EmailWatcher(
        vault_path=vault_path,
        credentials_path=credentials_path,
        token_path=token_path,
    )
    return watcher.run(query=query, max_emails=max_emails, dry_run=dry_run)
