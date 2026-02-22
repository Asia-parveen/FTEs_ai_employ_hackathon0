"""Gmail API authentication module - handles OAuth2 flow."""

import os
from pathlib import Path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Gmail API scope - read-only access to messages
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]


class GmailAuthError(Exception):
    """Raised when Gmail authentication fails."""

    pass


def authenticate(
    credentials_path: str | Path,
    token_path: str | Path,
) -> Credentials:
    """
    Authenticate with Gmail API using OAuth2.

    On first run, opens a browser for user to authorize.
    On subsequent runs, uses cached token.

    Args:
        credentials_path: Path to credentials.json from Google Cloud Console
        token_path: Path to store/load the OAuth token

    Returns:
        Valid Credentials object

    Raises:
        GmailAuthError: If authentication fails
    """
    credentials_path = Path(credentials_path)
    token_path = Path(token_path)

    if not credentials_path.exists():
        raise GmailAuthError(
            f"Credentials file not found: {credentials_path}\n"
            "Download from Google Cloud Console:\n"
            "1. Go to https://console.cloud.google.com/\n"
            "2. Enable Gmail API\n"
            "3. Create OAuth 2.0 credentials (Desktop application)\n"
            "4. Download and save as credentials.json"
        )

    creds = None

    # Load existing token if available
    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
        except Exception as e:
            # Token file corrupted, will re-authenticate
            creds = None

    # Check if credentials are valid
    if creds and creds.valid:
        return creds

    # Try to refresh expired credentials
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            _save_token(creds, token_path)
            return creds
        except Exception as e:
            # Refresh failed, need to re-authenticate
            creds = None

    # No valid credentials, need to authenticate
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
        creds = flow.run_local_server(port=0)
        _save_token(creds, token_path)
        return creds
    except Exception as e:
        raise GmailAuthError(f"Authentication failed: {e}")


def _save_token(creds: Credentials, token_path: Path):
    """Save credentials to token file."""
    token_path.parent.mkdir(parents=True, exist_ok=True)
    with open(token_path, "w") as f:
        f.write(creds.to_json())


def get_gmail_service(
    credentials_path: str | Path,
    token_path: str | Path,
):
    """
    Get an authenticated Gmail API service.

    Args:
        credentials_path: Path to credentials.json
        token_path: Path to token.json

    Returns:
        Gmail API service object
    """
    creds = authenticate(credentials_path, token_path)
    return build("gmail", "v1", credentials=creds)


def verify_connection(
    credentials_path: str | Path,
    token_path: str | Path,
) -> dict:
    """
    Verify Gmail API connection and return account info.

    Args:
        credentials_path: Path to credentials.json
        token_path: Path to token.json

    Returns:
        dict with 'email', 'messages_total' keys

    Raises:
        GmailAuthError: If connection fails
    """
    try:
        service = get_gmail_service(credentials_path, token_path)
        profile = service.users().getProfile(userId="me").execute()
        return {
            "email": profile.get("emailAddress"),
            "messages_total": profile.get("messagesTotal", 0),
        }
    except Exception as e:
        raise GmailAuthError(f"Failed to verify connection: {e}")
