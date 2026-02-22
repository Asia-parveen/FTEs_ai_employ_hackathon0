"""Odoo JSON-RPC Client - TASK-012a

Provides bidirectional communication with Odoo ERP via JSON-RPC 2.0 protocol.
Supports invoice, payment, partner, and accounting operations.
"""

import json
import logging
from typing import Any, Optional
from dataclasses import dataclass

try:
    import httpx
except ImportError:
    httpx = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


class OdooError(Exception):
    """Raised when Odoo API calls fail."""

    def __init__(self, message: str, code: int = 0, data: Any = None):
        super().__init__(message)
        self.code = code
        self.data = data


class OdooConnectionError(OdooError):
    """Raised when connection to Odoo fails."""


@dataclass
class OdooConfig:
    url: str
    db: str
    user: str
    api_key: str
    timeout: int = 30


class OdooClient:
    """JSON-RPC 2.0 client for Odoo ERP.

    Supports:
    - Authentication via API key
    - CRUD operations on Odoo models
    - Invoice sync (create, read, update)
    - Payment registration
    - Partner (client) management
    - Accounting journal entries
    """

    def __init__(self, config: OdooConfig):
        self.config = config
        self._uid: Optional[int] = None
        self._request_id = 0
        self._is_connected = False

        if httpx is None:
            logger.warning("httpx not installed - Odoo client will operate in dry-run mode")

    @property
    def is_connected(self) -> bool:
        return self._is_connected

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    def _build_payload(self, service: str, method: str, args: list) -> dict:
        """Build JSON-RPC 2.0 request payload."""
        return {
            "jsonrpc": "2.0",
            "id": self._next_id(),
            "method": "call",
            "params": {
                "service": service,
                "method": method,
                "args": args,
            },
        }

    async def _call(self, service: str, method: str, args: list) -> Any:
        """Execute a JSON-RPC call to Odoo."""
        if httpx is None:
            return self._dry_run_call(service, method, args)

        url = f"{self.config.url}/jsonrpc"
        payload = self._build_payload(service, method, args)

        try:
            async with httpx.AsyncClient(timeout=self.config.timeout) as client:
                response = await client.post(
                    url,
                    json=payload,
                    headers={"Content-Type": "application/json"},
                )
                response.raise_for_status()
                result = response.json()

                if "error" in result:
                    error = result["error"]
                    raise OdooError(
                        message=error.get("message", "Unknown Odoo error"),
                        code=error.get("code", 0),
                        data=error.get("data"),
                    )

                return result.get("result")

        except httpx.ConnectError as e:
            raise OdooConnectionError(f"Cannot connect to Odoo at {self.config.url}: {e}")
        except httpx.TimeoutException as e:
            raise OdooConnectionError(f"Odoo request timed out: {e}")

    def _dry_run_call(self, service: str, method: str, args: list) -> Any:
        """Simulate Odoo calls in dry-run mode."""
        logger.info(f"[DRY-RUN] Odoo {service}.{method}({args[:2]}...)")
        if method == "authenticate":
            return 1  # Simulated UID
        if method == "execute_kw":
            model = args[3] if len(args) > 3 else "unknown"
            operation = args[4] if len(args) > 4 else "unknown"
            if operation == "create":
                return 100  # Simulated record ID
            if operation == "search_read":
                return []
            if operation == "write":
                return True
        return None

    async def authenticate(self) -> int:
        """Authenticate with Odoo and get user ID."""
        result = await self._call(
            "common",
            "authenticate",
            [self.config.db, self.config.user, self.config.api_key, {}],
        )
        if not result:
            raise OdooError("Authentication failed - invalid credentials")
        self._uid = result
        self._is_connected = True
        logger.info(f"Authenticated with Odoo as UID {self._uid}")
        return self._uid

    async def execute(
        self, model: str, method: str, args: list = None, kwargs: dict = None
    ) -> Any:
        """Execute a method on an Odoo model."""
        if not self._uid:
            await self.authenticate()

        return await self._call(
            "object",
            "execute_kw",
            [
                self.config.db,
                self._uid,
                self.config.api_key,
                model,
                method,
                args or [],
                kwargs or {},
            ],
        )

    # ── Invoice Operations ──────────────────────────────────

    async def create_invoice(self, invoice_data: dict) -> int:
        """Create an invoice in Odoo.

        Args:
            invoice_data: Dict with partner_id, invoice_line_ids, etc.

        Returns:
            Odoo invoice record ID
        """
        odoo_vals = {
            "move_type": "out_invoice",
            "partner_id": invoice_data.get("partner_id"),
            "invoice_date": invoice_data.get("issue_date"),
            "invoice_date_due": invoice_data.get("due_date"),
            "ref": invoice_data.get("invoice_id", ""),
            "narration": invoice_data.get("notes", ""),
            "invoice_line_ids": [
                (
                    0,
                    0,
                    {
                        "name": line.get("description", ""),
                        "quantity": line.get("quantity", 1),
                        "price_unit": float(line.get("unit_price", 0)),
                    },
                )
                for line in invoice_data.get("line_items", [])
            ],
        }

        record_id = await self.execute("account.move", "create", [odoo_vals])
        logger.info(f"Created Odoo invoice {record_id} for {invoice_data.get('invoice_id')}")
        return record_id

    async def get_invoice(self, odoo_id: int) -> Optional[dict]:
        """Read an invoice from Odoo by ID."""
        results = await self.execute(
            "account.move",
            "search_read",
            [[["id", "=", odoo_id]]],
            {
                "fields": [
                    "name",
                    "partner_id",
                    "amount_total",
                    "amount_residual",
                    "state",
                    "invoice_date",
                    "invoice_date_due",
                    "ref",
                    "payment_state",
                ],
                "limit": 1,
            },
        )
        return results[0] if results else None

    async def search_invoices(
        self, domain: list = None, limit: int = 100
    ) -> list[dict]:
        """Search invoices in Odoo."""
        domain = domain or [["move_type", "=", "out_invoice"]]
        return await self.execute(
            "account.move",
            "search_read",
            [domain],
            {
                "fields": [
                    "name",
                    "partner_id",
                    "amount_total",
                    "amount_residual",
                    "state",
                    "ref",
                    "payment_state",
                ],
                "limit": limit,
            },
        )

    async def confirm_invoice(self, odoo_id: int) -> bool:
        """Confirm (post) a draft invoice in Odoo."""
        return await self.execute("account.move", "action_post", [[odoo_id]])

    # ── Payment Operations ──────────────────────────────────

    async def register_payment(self, payment_data: dict) -> int:
        """Register a payment in Odoo.

        Args:
            payment_data: Dict with amount, journal_id, partner_id, etc.

        Returns:
            Odoo payment record ID
        """
        odoo_vals = {
            "payment_type": "inbound",
            "partner_type": "customer",
            "partner_id": payment_data.get("partner_id"),
            "amount": float(payment_data.get("amount", 0)),
            "journal_id": payment_data.get("journal_id", 1),
            "ref": payment_data.get("payment_id", ""),
        }

        record_id = await self.execute("account.payment", "create", [odoo_vals])
        logger.info(f"Registered Odoo payment {record_id}")
        return record_id

    async def get_payment(self, odoo_id: int) -> Optional[dict]:
        """Read a payment from Odoo by ID."""
        results = await self.execute(
            "account.payment",
            "search_read",
            [[["id", "=", odoo_id]]],
            {
                "fields": [
                    "name",
                    "partner_id",
                    "amount",
                    "state",
                    "ref",
                    "payment_type",
                    "date",
                ],
                "limit": 1,
            },
        )
        return results[0] if results else None

    # ── Partner Operations ──────────────────────────────────

    async def find_or_create_partner(self, client_id: str, client_name: str) -> int:
        """Find an existing partner by ref or create a new one.

        Returns:
            Odoo partner record ID
        """
        # Search by external reference
        results = await self.execute(
            "res.partner",
            "search_read",
            [[["ref", "=", client_id]]],
            {"fields": ["id", "name"], "limit": 1},
        )

        if results:
            return results[0]["id"]

        # Create new partner
        partner_id = await self.execute(
            "res.partner",
            "create",
            [{"name": client_name, "ref": client_id, "customer_rank": 1}],
        )
        logger.info(f"Created Odoo partner {partner_id} for {client_name}")
        return partner_id

    # ── Accounting Operations ──────────────────────────────────

    async def get_account_balance(self, account_code: str) -> float:
        """Get the balance of an account by code."""
        results = await self.execute(
            "account.account",
            "search_read",
            [[["code", "=", account_code]]],
            {"fields": ["id", "name", "current_balance"], "limit": 1},
        )
        if results:
            return results[0].get("current_balance", 0.0)
        return 0.0

    async def get_journal_entries(
        self, date_from: str, date_to: str, journal_id: int = None
    ) -> list[dict]:
        """Get journal entries within a date range."""
        domain = [["date", ">=", date_from], ["date", "<=", date_to]]
        if journal_id:
            domain.append(["journal_id", "=", journal_id])

        return await self.execute(
            "account.move.line",
            "search_read",
            [domain],
            {
                "fields": [
                    "name",
                    "account_id",
                    "debit",
                    "credit",
                    "balance",
                    "date",
                    "move_id",
                ],
                "limit": 500,
            },
        )

    # ── Health Check ──────────────────────────────────────

    async def health_check(self) -> dict:
        """Check Odoo connection health."""
        try:
            version = await self._call("common", "version", [])
            return {
                "status": "healthy",
                "connected": self._is_connected,
                "uid": self._uid,
                "server_version": version.get("server_version") if version else "unknown",
            }
        except (OdooError, OdooConnectionError) as e:
            return {
                "status": "unhealthy",
                "connected": False,
                "error": str(e),
            }
