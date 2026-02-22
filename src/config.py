"""Configuration loader - loads and validates environment variables."""

import os
from pathlib import Path
from dataclasses import dataclass
from dotenv import load_dotenv


@dataclass
class Config:
    """Application configuration."""

    vault_path: Path
    gmail_credentials_path: Path
    gmail_token_path: Path
    polling_interval_minutes: int
    dry_run: bool
    verbose: bool
    # Silver Tier settings
    silver_features_enabled: bool = False
    whatsapp_dummy_enabled: bool = False
    whatsapp_dummy_frequency: int = 300
    mcp_server_url: str = ""
    max_mcp_retry_attempts: int = 3
    mcp_retry_delay_seconds: int = 30
    # Gold Tier settings
    gold_features_enabled: bool = False
    odoo_url: str = ""
    odoo_db: str = ""
    odoo_user: str = ""
    odoo_api_key: str = ""
    payment_gateway_url: str = ""
    payment_gateway_api_key: str = ""
    invoice_default_currency: str = "USD"
    invoice_default_payment_terms: str = "Net 30"
    invoice_tax_rate: float = 0.0
    invoice_overdue_reminder_days: list[int] | None = None
    financial_auto_approve_limit: float = 500.0
    financial_manager_approve_limit: float = 5000.0
    financial_ceo_approve_limit: float = 50000.0
    financial_daily_exposure_limit: float = 100000.0

    def __post_init__(self):
        if self.invoice_overdue_reminder_days is None:
            self.invoice_overdue_reminder_days = [7, 14, 30]

    def validate(self) -> list[str]:
        """
        Validate configuration paths exist.

        Returns:
            List of error messages (empty if valid)
        """
        errors = []

        if not self.vault_path.exists():
            errors.append(f"Vault path does not exist: {self.vault_path}")

        if not self.gmail_credentials_path.exists():
            errors.append(
                f"Gmail credentials not found: {self.gmail_credentials_path}\n"
                "  Download from Google Cloud Console and place at this path."
            )

        # token.json is created on first auth, so don't require it to exist

        if self.polling_interval_minutes < 1:
            errors.append("Polling interval must be at least 1 minute")

        return errors


class ConfigError(Exception):
    """Raised when configuration is invalid or missing."""

    pass


def load_config(env_path: str | Path | None = None) -> Config:
    """
    Load configuration from environment variables.

    Args:
        env_path: Optional path to .env file (defaults to .env in current dir)

    Returns:
        Config object with validated settings

    Raises:
        ConfigError: If required environment variables are missing
    """
    # Load .env file
    if env_path:
        load_dotenv(env_path)
    else:
        load_dotenv()

    errors = []

    # Required: VAULT_PATH
    vault_path_str = os.getenv("VAULT_PATH")
    if not vault_path_str:
        errors.append("VAULT_PATH environment variable is required")
        vault_path = Path(".")  # Placeholder
    else:
        vault_path = Path(vault_path_str).expanduser().resolve()

    # Required: GMAIL_CREDENTIALS_PATH
    creds_path_str = os.getenv("GMAIL_CREDENTIALS_PATH", "./credentials.json")
    gmail_credentials_path = Path(creds_path_str).expanduser().resolve()

    # Optional: GMAIL_TOKEN_PATH
    token_path_str = os.getenv("GMAIL_TOKEN_PATH", "./token.json")
    gmail_token_path = Path(token_path_str).expanduser().resolve()

    # Optional: POLLING_INTERVAL_MINUTES
    polling_str = os.getenv("POLLING_INTERVAL_MINUTES", "5")
    try:
        polling_interval_minutes = int(polling_str)
    except ValueError:
        errors.append(f"POLLING_INTERVAL_MINUTES must be an integer, got: {polling_str}")
        polling_interval_minutes = 5

    # Optional: DRY_RUN
    dry_run_str = os.getenv("DRY_RUN", "false").lower()
    dry_run = dry_run_str in ("true", "1", "yes")

    # Optional: VERBOSE
    verbose_str = os.getenv("VERBOSE", "false").lower()
    verbose = verbose_str in ("true", "1", "yes")

    # Silver Tier: Optional settings
    silver_features_str = os.getenv("SILVER_FEATURES_ENABLED", "false").lower()
    silver_features_enabled = silver_features_str in ("true", "1", "yes")

    whatsapp_dummy_str = os.getenv("WHATSAPP_DUMMY_ENABLED", "false").lower()
    whatsapp_dummy_enabled = whatsapp_dummy_str in ("true", "1", "yes")

    whatsapp_freq_str = os.getenv("WHATSAPP_DUMMY_FREQUENCY", "300")
    try:
        whatsapp_dummy_frequency = int(whatsapp_freq_str)
    except ValueError:
        whatsapp_dummy_frequency = 300

    mcp_server_url = os.getenv("MCP_SERVER_URL", "")

    mcp_retry_str = os.getenv("MAX_MCP_RETRY_ATTEMPTS", "3")
    try:
        max_mcp_retry_attempts = int(mcp_retry_str)
    except ValueError:
        max_mcp_retry_attempts = 3

    mcp_delay_str = os.getenv("MCP_RETRY_DELAY_SECONDS", "30")
    try:
        mcp_retry_delay_seconds = int(mcp_delay_str)
    except ValueError:
        mcp_retry_delay_seconds = 30

    # Gold Tier settings
    gold_features_str = os.getenv("GOLD_FEATURES_ENABLED", "false").lower()
    gold_features_enabled = gold_features_str in ("true", "1", "yes")

    odoo_url = os.getenv("ODOO_URL", "")
    odoo_db = os.getenv("ODOO_DB", "")
    odoo_user = os.getenv("ODOO_USER", "")
    odoo_api_key = os.getenv("ODOO_API_KEY", "")

    payment_gateway_url = os.getenv("PAYMENT_GATEWAY_URL", "")
    payment_gateway_api_key = os.getenv("PAYMENT_GATEWAY_API_KEY", "")

    invoice_default_currency = os.getenv("INVOICE_DEFAULT_CURRENCY", "USD")
    invoice_default_payment_terms = os.getenv("INVOICE_DEFAULT_PAYMENT_TERMS", "Net 30")

    tax_rate_str = os.getenv("INVOICE_TAX_RATE", "0.0")
    try:
        invoice_tax_rate = float(tax_rate_str)
    except ValueError:
        invoice_tax_rate = 0.0

    reminder_days_str = os.getenv("INVOICE_OVERDUE_REMINDER_DAYS", "7,14,30")
    try:
        invoice_overdue_reminder_days = [int(d.strip()) for d in reminder_days_str.split(",")]
    except ValueError:
        invoice_overdue_reminder_days = [7, 14, 30]

    auto_approve_str = os.getenv("FINANCIAL_AUTO_APPROVE_LIMIT", "500")
    try:
        financial_auto_approve_limit = float(auto_approve_str)
    except ValueError:
        financial_auto_approve_limit = 500.0

    manager_approve_str = os.getenv("FINANCIAL_MANAGER_APPROVE_LIMIT", "5000")
    try:
        financial_manager_approve_limit = float(manager_approve_str)
    except ValueError:
        financial_manager_approve_limit = 5000.0

    ceo_approve_str = os.getenv("FINANCIAL_CEO_APPROVE_LIMIT", "50000")
    try:
        financial_ceo_approve_limit = float(ceo_approve_str)
    except ValueError:
        financial_ceo_approve_limit = 50000.0

    daily_exposure_str = os.getenv("FINANCIAL_DAILY_EXPOSURE_LIMIT", "100000")
    try:
        financial_daily_exposure_limit = float(daily_exposure_str)
    except ValueError:
        financial_daily_exposure_limit = 100000.0

    if errors:
        raise ConfigError("Configuration errors:\n" + "\n".join(f"  - {e}" for e in errors))

    return Config(
        vault_path=vault_path,
        gmail_credentials_path=gmail_credentials_path,
        gmail_token_path=gmail_token_path,
        polling_interval_minutes=polling_interval_minutes,
        dry_run=dry_run,
        verbose=verbose,
        silver_features_enabled=silver_features_enabled,
        whatsapp_dummy_enabled=whatsapp_dummy_enabled,
        whatsapp_dummy_frequency=whatsapp_dummy_frequency,
        mcp_server_url=mcp_server_url,
        max_mcp_retry_attempts=max_mcp_retry_attempts,
        mcp_retry_delay_seconds=mcp_retry_delay_seconds,
        gold_features_enabled=gold_features_enabled,
        odoo_url=odoo_url,
        odoo_db=odoo_db,
        odoo_user=odoo_user,
        odoo_api_key=odoo_api_key,
        payment_gateway_url=payment_gateway_url,
        payment_gateway_api_key=payment_gateway_api_key,
        invoice_default_currency=invoice_default_currency,
        invoice_default_payment_terms=invoice_default_payment_terms,
        invoice_tax_rate=invoice_tax_rate,
        invoice_overdue_reminder_days=invoice_overdue_reminder_days,
        financial_auto_approve_limit=financial_auto_approve_limit,
        financial_manager_approve_limit=financial_manager_approve_limit,
        financial_ceo_approve_limit=financial_ceo_approve_limit,
        financial_daily_exposure_limit=financial_daily_exposure_limit,
    )


def get_default_config() -> Config:
    """
    Get a default configuration for testing.

    Returns:
        Config with default values (paths may not exist)
    """
    return Config(
        vault_path=Path("./vault"),
        gmail_credentials_path=Path("./credentials.json"),
        gmail_token_path=Path("./token.json"),
        polling_interval_minutes=5,
        dry_run=True,
        verbose=False,
    )
