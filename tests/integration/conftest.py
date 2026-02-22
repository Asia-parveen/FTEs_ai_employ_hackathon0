"""Conftest for integration tests.

Mocks external dependencies (Google API libraries) that are not available
in the test environment but are transitively imported by production code.
"""

import sys
from unittest.mock import MagicMock

# Pre-mock Google API modules so the import chain
# (integration -> email_watcher -> gmail_auth -> google_auth_oauthlib)
# does not fail when the packages are not installed.
for mod in [
    "google",
    "google.auth",
    "google.auth.transport",
    "google.auth.transport.requests",
    "google.oauth2",
    "google.oauth2.credentials",
    "google_auth_oauthlib",
    "google_auth_oauthlib.flow",
    "googleapiclient",
    "googleapiclient.discovery",
]:
    if mod not in sys.modules:
        sys.modules[mod] = MagicMock()
