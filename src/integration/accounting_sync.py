"""Accounting Sync Service - TASK-012a/b

Bidirectional synchronization between vault financial records and Odoo ERP.
Handles invoice sync, payment sync, and audit trail logging.
"""

import json
import logging
from datetime import datetime, date
from decimal import Decimal
from pathlib import Path
from typing import Optional

from src.models.financial import (
    Invoice,
    InvoiceStatus,
    Payment,
    PaymentStatus,
)
from src.integration.odoo_client import OdooClient, OdooError

logger = logging.getLogger(__name__)


class SyncResult:
    """Result of a sync operation."""

    def __init__(self, direction: str, entity_type: str):
        self.direction = direction  # "vault_to_odoo" or "odoo_to_vault"
        self.entity_type = entity_type
        self.synced: list[str] = []
        self.failed: list[dict] = []
        self.skipped: list[str] = []
        self.timestamp = datetime.now()

    @property
    def success_count(self) -> int:
        return len(self.synced)

    @property
    def failure_count(self) -> int:
        return len(self.failed)

    def to_dict(self) -> dict:
        return {
            "direction": self.direction,
            "entity_type": self.entity_type,
            "synced_count": self.success_count,
            "failed_count": self.failure_count,
            "skipped_count": len(self.skipped),
            "synced_ids": self.synced,
            "failed": self.failed,
            "skipped_ids": self.skipped,
            "timestamp": self.timestamp.isoformat(),
        }


class AccountingSyncService:
    """Bidirectional sync between vault financial records and Odoo ERP.

    Responsibilities:
    - Push new vault invoices to Odoo
    - Push payment records to Odoo
    - Pull invoice status updates from Odoo
    - Maintain a sync mapping (vault_id <-> odoo_id)
    - Log all sync operations for audit
    """

    def __init__(self, vault_path: Path, odoo_client: OdooClient):
        self.vault_path = vault_path
        self.odoo = odoo_client
        self.invoices_root = vault_path / "financials" / "invoices"
        self.payments_root = vault_path / "financials" / "payments"
        self.audit_root = vault_path / "audit_logs"
        self._sync_map_path = vault_path / "financials" / ".sync_map.json"
        self._sync_map = self._load_sync_map()

    def _load_sync_map(self) -> dict:
        """Load the vault_id <-> odoo_id mapping."""
        if self._sync_map_path.exists():
            return json.loads(self._sync_map_path.read_text(encoding="utf-8"))
        return {"invoices": {}, "payments": {}, "partners": {}}

    def _save_sync_map(self) -> None:
        """Persist the sync mapping."""
        self._sync_map_path.parent.mkdir(parents=True, exist_ok=True)
        self._sync_map_path.write_text(
            json.dumps(self._sync_map, indent=2), encoding="utf-8"
        )

    async def sync_invoice_to_odoo(self, invoice: Invoice) -> Optional[int]:
        """Push a vault invoice to Odoo.

        Returns:
            Odoo record ID if successful, None if failed
        """
        # Check if already synced
        if invoice.invoice_id in self._sync_map["invoices"]:
            logger.debug(f"Invoice {invoice.invoice_id} already synced to Odoo")
            return self._sync_map["invoices"][invoice.invoice_id]

        try:
            # Find or create partner in Odoo
            partner_id = await self.odoo.find_or_create_partner(
                invoice.client_id, invoice.client_name
            )
            self._sync_map["partners"][invoice.client_id] = partner_id

            # Create invoice in Odoo
            invoice_data = {
                "partner_id": partner_id,
                "invoice_id": invoice.invoice_id,
                "issue_date": invoice.issue_date.isoformat(),
                "due_date": invoice.due_date.isoformat(),
                "notes": invoice.notes,
                "line_items": [
                    {
                        "description": item.description,
                        "quantity": item.quantity,
                        "unit_price": str(item.unit_price),
                    }
                    for item in invoice.line_items
                ],
            }

            odoo_id = await self.odoo.create_invoice(invoice_data)
            self._sync_map["invoices"][invoice.invoice_id] = odoo_id
            self._save_sync_map()

            # If invoice is sent, confirm it in Odoo
            if invoice.status in [InvoiceStatus.SENT, InvoiceStatus.PAID]:
                await self.odoo.confirm_invoice(odoo_id)

            self._log_audit(
                "invoice_synced",
                f"Invoice {invoice.invoice_id} synced to Odoo as {odoo_id}",
                {"vault_id": invoice.invoice_id, "odoo_id": odoo_id},
            )

            return odoo_id

        except OdooError as e:
            logger.error(f"Failed to sync invoice {invoice.invoice_id}: {e}")
            self._log_audit(
                "invoice_sync_failed",
                f"Failed to sync invoice {invoice.invoice_id}: {e}",
                {"vault_id": invoice.invoice_id, "error": str(e)},
            )
            return None

    async def sync_payment_to_odoo(self, payment: Payment) -> Optional[int]:
        """Push a vault payment to Odoo.

        Returns:
            Odoo record ID if successful, None if failed
        """
        if payment.payment_id in self._sync_map["payments"]:
            return self._sync_map["payments"][payment.payment_id]

        try:
            partner_id = self._sync_map["partners"].get(payment.client_id)
            if not partner_id:
                partner_id = await self.odoo.find_or_create_partner(
                    payment.client_id, payment.client_id
                )
                self._sync_map["partners"][payment.client_id] = partner_id

            payment_data = {
                "partner_id": partner_id,
                "amount": str(payment.amount),
                "payment_id": payment.payment_id,
                "journal_id": 1,  # Default journal; configure per deployment
            }

            odoo_id = await self.odoo.register_payment(payment_data)
            self._sync_map["payments"][payment.payment_id] = odoo_id
            self._save_sync_map()

            self._log_audit(
                "payment_synced",
                f"Payment {payment.payment_id} synced to Odoo as {odoo_id}",
                {"vault_id": payment.payment_id, "odoo_id": odoo_id},
            )

            return odoo_id

        except OdooError as e:
            logger.error(f"Failed to sync payment {payment.payment_id}: {e}")
            return None

    async def sync_all_invoices(self, status: Optional[InvoiceStatus] = None) -> SyncResult:
        """Sync all vault invoices to Odoo.

        Args:
            status: Optional status filter (sync only invoices in this status)

        Returns:
            SyncResult with counts of synced/failed/skipped
        """
        result = SyncResult("vault_to_odoo", "invoice")
        statuses = [status] if status else [InvoiceStatus.SENT, InvoiceStatus.PAID]

        for s in statuses:
            status_dir = self.invoices_root / s.value
            if not status_dir.exists():
                continue

            for file_path in status_dir.glob("*.json"):
                try:
                    invoice = Invoice.load_from_vault(file_path)

                    if invoice.invoice_id in self._sync_map["invoices"]:
                        result.skipped.append(invoice.invoice_id)
                        continue

                    odoo_id = await self.sync_invoice_to_odoo(invoice)
                    if odoo_id:
                        result.synced.append(invoice.invoice_id)
                    else:
                        result.failed.append({
                            "id": invoice.invoice_id,
                            "error": "Sync returned None",
                        })
                except Exception as e:
                    result.failed.append({"id": str(file_path), "error": str(e)})

        logger.info(
            f"Invoice sync complete: {result.success_count} synced, "
            f"{result.failure_count} failed, {len(result.skipped)} skipped"
        )
        return result

    async def sync_all_payments(self, status: Optional[PaymentStatus] = None) -> SyncResult:
        """Sync all vault payments to Odoo."""
        result = SyncResult("vault_to_odoo", "payment")
        statuses = [status] if status else [PaymentStatus.COMPLETED]

        for s in statuses:
            status_dir = self.payments_root / s.value
            if not status_dir.exists():
                continue

            for file_path in status_dir.glob("*.json"):
                try:
                    payment = Payment.load_from_vault(file_path)

                    if payment.payment_id in self._sync_map["payments"]:
                        result.skipped.append(payment.payment_id)
                        continue

                    odoo_id = await self.sync_payment_to_odoo(payment)
                    if odoo_id:
                        result.synced.append(payment.payment_id)
                    else:
                        result.failed.append({
                            "id": payment.payment_id,
                            "error": "Sync returned None",
                        })
                except Exception as e:
                    result.failed.append({"id": str(file_path), "error": str(e)})

        logger.info(
            f"Payment sync complete: {result.success_count} synced, "
            f"{result.failure_count} failed, {len(result.skipped)} skipped"
        )
        return result

    async def pull_invoice_updates(self) -> SyncResult:
        """Pull invoice status updates from Odoo to vault.

        Checks Odoo for payment_state changes and updates vault accordingly.
        """
        result = SyncResult("odoo_to_vault", "invoice")

        for vault_id, odoo_id in self._sync_map["invoices"].items():
            try:
                odoo_invoice = await self.odoo.get_invoice(odoo_id)
                if not odoo_invoice:
                    result.skipped.append(vault_id)
                    continue

                odoo_payment_state = odoo_invoice.get("payment_state", "not_paid")

                # Load vault invoice
                vault_invoice = self._find_vault_invoice(vault_id)
                if not vault_invoice:
                    result.skipped.append(vault_id)
                    continue

                # Update vault status based on Odoo state
                if (
                    odoo_payment_state == "paid"
                    and vault_invoice.status != InvoiceStatus.PAID
                ):
                    old_status = vault_invoice.status
                    # Attempt transition
                    try:
                        vault_invoice.transition_to(InvoiceStatus.PAID)
                        self._move_vault_invoice(vault_invoice, old_status)
                        result.synced.append(vault_id)
                        logger.info(f"Updated vault invoice {vault_id} to PAID from Odoo")
                    except Exception as e:
                        result.failed.append({"id": vault_id, "error": str(e)})
                else:
                    result.skipped.append(vault_id)

            except OdooError as e:
                result.failed.append({"id": vault_id, "error": str(e)})

        return result

    def _find_vault_invoice(self, invoice_id: str) -> Optional[Invoice]:
        """Find an invoice in the vault by ID."""
        for status in InvoiceStatus:
            file_path = self.invoices_root / status.value / f"{invoice_id}.json"
            if file_path.exists():
                return Invoice.load_from_vault(file_path)
        return None

    def _move_vault_invoice(self, invoice: Invoice, old_status: InvoiceStatus) -> None:
        """Move invoice file from old status dir to new status dir."""
        old_path = self.invoices_root / old_status.value / f"{invoice.invoice_id}.json"
        new_path = invoice.save_to_vault(self.vault_path)
        if old_path.exists() and old_path != new_path:
            old_path.unlink()

    def _log_audit(self, event_type: str, message: str, data: dict) -> None:
        """Log a sync event to the audit trail."""
        audit_dir = self.audit_root / "daily"
        audit_dir.mkdir(parents=True, exist_ok=True)

        today = date.today().isoformat()
        audit_file = audit_dir / f"sync-{today}.jsonl"

        entry = {
            "timestamp": datetime.now().isoformat(),
            "event_type": event_type,
            "message": message,
            "data": data,
        }

        with open(audit_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def get_sync_status(self) -> dict:
        """Get current sync status summary."""
        return {
            "synced_invoices": len(self._sync_map.get("invoices", {})),
            "synced_payments": len(self._sync_map.get("payments", {})),
            "synced_partners": len(self._sync_map.get("partners", {})),
        }
