"""External event detection (email, WhatsApp watchers)."""

import os
from pathlib import Path

from .base_watcher import WatcherResult

# Conditional import for WhatsApp dummy watcher
whatsapp_dummy_available = False
whatsapp_dummy_watcher = None

# Check if WhatsApp dummy watcher should be enabled
if os.getenv("WHATSAPP_DUMMY_ENABLED", "false").lower() == "true":
    try:
        from .whatsapp_dummy_watcher import WhatsAppDummyWatcher
        whatsapp_dummy_available = True
    except ImportError:
        # WhatsApp dummy watcher not available
        pass


def run_whatsapp_watcher(vault_path: Path) -> WatcherResult | None:
    """Run the WhatsApp dummy watcher if enabled.

    Args:
        vault_path: Path to vault root

    Returns:
        WatcherResult or None if not enabled/available
    """
    if not whatsapp_dummy_available:
        return None

    try:
        watcher = WhatsAppDummyWatcher(vault_path)
        return watcher.run_once()
    except Exception as e:
        print(f"WhatsApp dummy watcher failed: {e}")
        return None
