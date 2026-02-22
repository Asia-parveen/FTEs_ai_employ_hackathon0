"""Tests for Silver tier configuration loading."""

import pytest
from pathlib import Path
import tempfile
import sys

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.config import load_config, Config


@pytest.fixture
def temp_vault():
    """Create a temporary vault directory."""
    temp_dir = tempfile.mkdtemp()
    vault_path = Path(temp_dir) / "vault"
    vault_path.mkdir()
    return vault_path


def test_silver_features_enabled_loaded(temp_vault, monkeypatch):
    """Config should load SILVER_FEATURES_ENABLED env var."""
    monkeypatch.setenv("VAULT_PATH", str(temp_vault))
    monkeypatch.setenv("SILVER_FEATURES_ENABLED", "true")
    config = load_config()
    assert config.silver_features_enabled is True


def test_whatsapp_dummy_enabled_loaded(temp_vault, monkeypatch):
    """Config should load WHATSAPP_DUMMY_ENABLED env var."""
    monkeypatch.setenv("VAULT_PATH", str(temp_vault))
    monkeypatch.setenv("WHATSAPP_DUMMY_ENABLED", "true")
    config = load_config()
    assert config.whatsapp_dummy_enabled is True


def test_whatsapp_frequency_loaded(temp_vault, monkeypatch):
    """Config should load WHATSAPP_DUMMY_FREQUENCY env var."""
    monkeypatch.setenv("VAULT_PATH", str(temp_vault))
    monkeypatch.setenv("WHATSAPP_DUMMY_FREQUENCY", "600")
    config = load_config()
    assert config.whatsapp_dummy_frequency == 600


def test_mcp_server_url_loaded(temp_vault, monkeypatch):
    """Config should load MCP_SERVER_URL env var."""
    monkeypatch.setenv("VAULT_PATH", str(temp_vault))
    monkeypatch.setenv("MCP_SERVER_URL", "http://localhost:3000")
    config = load_config()
    assert config.mcp_server_url == "http://localhost:3000"


def test_mcp_retry_settings_loaded(temp_vault, monkeypatch):
    """Config should load MCP retry settings."""
    monkeypatch.setenv("VAULT_PATH", str(temp_vault))
    monkeypatch.setenv("MAX_MCP_RETRY_ATTEMPTS", "5")
    monkeypatch.setenv("MCP_RETRY_DELAY_SECONDS", "60")
    config = load_config()
    assert config.max_mcp_retry_attempts == 5
    assert config.mcp_retry_delay_seconds == 60


def test_silver_defaults_when_not_set(temp_vault, monkeypatch, tmp_path):
    """Silver fields should have sensible defaults when env vars not set."""
    # Create a minimal .env with only VAULT_PATH to avoid loading project .env
    minimal_env = tmp_path / ".env.minimal"
    minimal_env.write_text(f"VAULT_PATH={temp_vault}\n")
    # Clear any existing Silver env vars from process environment
    monkeypatch.delenv("SILVER_FEATURES_ENABLED", raising=False)
    monkeypatch.delenv("WHATSAPP_DUMMY_ENABLED", raising=False)
    monkeypatch.delenv("WHATSAPP_DUMMY_FREQUENCY", raising=False)
    monkeypatch.delenv("MCP_SERVER_URL", raising=False)
    monkeypatch.delenv("MAX_MCP_RETRY_ATTEMPTS", raising=False)
    monkeypatch.delenv("MCP_RETRY_DELAY_SECONDS", raising=False)
    config = load_config(env_path=str(minimal_env))
    assert config.silver_features_enabled is False
    assert config.whatsapp_dummy_enabled is False
    assert config.whatsapp_dummy_frequency == 300
    assert config.mcp_server_url == ""
    assert config.max_mcp_retry_attempts == 3
    assert config.mcp_retry_delay_seconds == 30
