"""Gold Tier financial data models.

Implements Invoice, Payment, Subscription, and Approval entities
matching the data-model.md specification with validation and state transitions.
"""

import json
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from pathlib import Path
from typing import Optional


class InvoiceStatus(Enum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"
    DISPUTED = "disputed"


class PaymentStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"
    CANCELLED = "cancelled"


class PaymentMethod(Enum):
    CREDIT_CARD = "credit_card"
    BANK_TRANSFER = "bank_transfer"
    PAYPAL = "paypal"
    CHECK = "check"
    OTHER = "other"


class SubscriptionStatus(Enum):
    ACTIVE = "active"
    TRIAL = "trial"
    SUSPENDED = "suspended"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class BillingCycle(Enum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    ANNUALLY = "annually"


class ApprovalStatus(Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class ApprovalType(Enum):
    FINANCIAL = "financial"
    OPERATIONAL = "operational"
    POLICY = "policy"


class RiskLevel(Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# Valid state transitions per entity
INVOICE_TRANSITIONS = {
    InvoiceStatus.DRAFT: [InvoiceStatus.SENT, InvoiceStatus.CANCELLED],
    InvoiceStatus.SENT: [InvoiceStatus.PAID, InvoiceStatus.OVERDUE, InvoiceStatus.CANCELLED],
    InvoiceStatus.OVERDUE: [InvoiceStatus.PAID, InvoiceStatus.CANCELLED, InvoiceStatus.DISPUTED],
    InvoiceStatus.DISPUTED: [InvoiceStatus.PAID, InvoiceStatus.CANCELLED],
    InvoiceStatus.PAID: [],
    InvoiceStatus.CANCELLED: [],
}

PAYMENT_TRANSITIONS = {
    PaymentStatus.PENDING: [PaymentStatus.PROCESSING, PaymentStatus.CANCELLED],
    PaymentStatus.PROCESSING: [PaymentStatus.COMPLETED, PaymentStatus.FAILED],
    PaymentStatus.COMPLETED: [PaymentStatus.REFUNDED],
    PaymentStatus.FAILED: [PaymentStatus.PENDING, PaymentStatus.CANCELLED],
    PaymentStatus.REFUNDED: [],
    PaymentStatus.CANCELLED: [],
}

SUBSCRIPTION_TRANSITIONS = {
    SubscriptionStatus.TRIAL: [SubscriptionStatus.ACTIVE, SubscriptionStatus.CANCELLED],
    SubscriptionStatus.ACTIVE: [SubscriptionStatus.SUSPENDED, SubscriptionStatus.CANCELLED],
    SubscriptionStatus.SUSPENDED: [
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.CANCELLED,
        SubscriptionStatus.EXPIRED,
    ],
    SubscriptionStatus.CANCELLED: [],
    SubscriptionStatus.EXPIRED: [],
}


class InvalidTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""


class ValidationError(Exception):
    """Raised when model validation fails."""


def _generate_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def _decimal_to_str(val: Decimal) -> str:
    return str(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _serialize_value(v):
    """Recursively serialize a value to JSON-safe format."""
    if isinstance(v, Enum):
        return v.value
    elif isinstance(v, Decimal):
        return _decimal_to_str(v)
    elif isinstance(v, (datetime, date)):
        return v.isoformat()
    elif isinstance(v, Path):
        return str(v)
    elif isinstance(v, dict):
        return {k: _serialize_value(val) for k, val in v.items()}
    elif isinstance(v, list):
        return [_serialize_value(item) for item in v]
    return v


def _serialize(obj) -> dict:
    """Serialize a dataclass to a JSON-safe dict."""
    result = {}
    for k, v in asdict(obj).items():
        result[k] = _serialize_value(v)
    return result


@dataclass
class LineItem:
    item_id: str
    description: str
    quantity: int
    unit_price: Decimal
    total_amount: Decimal = field(init=False)

    def __post_init__(self):
        self.total_amount = Decimal(str(self.quantity)) * self.unit_price

    def validate(self) -> list[str]:
        errors = []
        if self.quantity <= 0:
            errors.append("Line item quantity must be positive")
        if self.unit_price < 0:
            errors.append("Line item unit price must be non-negative")
        return errors


@dataclass
class Invoice:
    client_id: str
    client_name: str
    amount: Decimal
    currency: str
    due_date: date
    issue_date: date
    line_items: list[LineItem]
    invoice_id: str = field(default_factory=lambda: _generate_id("INV"))
    status: InvoiceStatus = InvoiceStatus.DRAFT
    payment_terms: str = "Net 30"
    tax_amount: Decimal = Decimal("0.00")
    total_amount: Decimal = Decimal("0.00")
    notes: str = ""
    payment_reference: str = ""
    last_reminder_sent: Optional[datetime] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        if self.total_amount == Decimal("0.00"):
            self.total_amount = self.amount + self.tax_amount

    def validate(self) -> list[str]:
        errors = []
        if self.amount <= 0:
            errors.append("Invoice amount must be positive")
        if self.due_date < self.issue_date:
            errors.append("Due date must be on or after issue date")
        for item in self.line_items:
            errors.extend(item.validate())
        line_total = sum(item.total_amount for item in self.line_items)
        expected_total = line_total + self.tax_amount
        if abs(self.total_amount - expected_total) > Decimal("0.01"):
            errors.append(
                f"Total amount {self.total_amount} does not match "
                f"sum of line items + tax {expected_total}"
            )
        return errors

    def transition_to(self, new_status: InvoiceStatus) -> None:
        allowed = INVOICE_TRANSITIONS.get(self.status, [])
        if new_status not in allowed:
            raise InvalidTransitionError(
                f"Cannot transition invoice from {self.status.value} to {new_status.value}"
            )
        self.status = new_status
        self.updated_at = datetime.now()

    def is_overdue(self) -> bool:
        return self.status == InvoiceStatus.SENT and date.today() > self.due_date

    def to_dict(self) -> dict:
        return _serialize(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def save_to_vault(self, vault_path: Path) -> Path:
        """Save invoice as JSON file in the appropriate vault status directory."""
        status_dir = vault_path / "financials" / "invoices" / self.status.value
        status_dir.mkdir(parents=True, exist_ok=True)
        file_path = status_dir / f"{self.invoice_id}.json"
        file_path.write_text(self.to_json(), encoding="utf-8")
        return file_path

    @classmethod
    def from_dict(cls, data: dict) -> "Invoice":
        line_items = [
            LineItem(
                item_id=li["item_id"],
                description=li["description"],
                quantity=li["quantity"],
                unit_price=Decimal(str(li["unit_price"])),
            )
            for li in data.get("line_items", [])
        ]
        return cls(
            invoice_id=data.get("invoice_id", _generate_id("INV")),
            client_id=data["client_id"],
            client_name=data["client_name"],
            amount=Decimal(str(data["amount"])),
            currency=data.get("currency", "USD"),
            due_date=date.fromisoformat(data["due_date"])
            if isinstance(data["due_date"], str)
            else data["due_date"],
            issue_date=date.fromisoformat(data["issue_date"])
            if isinstance(data["issue_date"], str)
            else data["issue_date"],
            line_items=line_items,
            status=InvoiceStatus(data.get("status", "draft")),
            payment_terms=data.get("payment_terms", "Net 30"),
            tax_amount=Decimal(str(data.get("tax_amount", "0.00"))),
            total_amount=Decimal(str(data.get("total_amount", "0.00"))),
            notes=data.get("notes", ""),
            payment_reference=data.get("payment_reference", ""),
        )

    @classmethod
    def load_from_vault(cls, file_path: Path) -> "Invoice":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return cls.from_dict(data)


@dataclass
class Payment:
    invoice_id: str
    client_id: str
    amount: Decimal
    currency: str
    method: PaymentMethod
    payment_id: str = field(default_factory=lambda: _generate_id("PAY"))
    status: PaymentStatus = PaymentStatus.PENDING
    transaction_id: str = ""
    gateway_response: str = ""
    processed_at: Optional[datetime] = None
    processed_by: str = ""
    refunded_at: Optional[datetime] = None
    refund_reason: str = ""
    fee_amount: Decimal = Decimal("0.00")
    net_amount: Decimal = Decimal("0.00")
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self):
        if self.net_amount == Decimal("0.00") and self.amount > 0:
            self.net_amount = self.amount - self.fee_amount

    def validate(self) -> list[str]:
        errors = []
        if self.amount <= 0:
            errors.append("Payment amount must be positive")
        if self.status == PaymentStatus.COMPLETED and not self.transaction_id:
            errors.append("Completed payments require a transaction ID")
        return errors

    def transition_to(self, new_status: PaymentStatus) -> None:
        allowed = PAYMENT_TRANSITIONS.get(self.status, [])
        if new_status not in allowed:
            raise InvalidTransitionError(
                f"Cannot transition payment from {self.status.value} to {new_status.value}"
            )
        self.status = new_status
        if new_status == PaymentStatus.COMPLETED:
            self.processed_at = datetime.now()
        elif new_status == PaymentStatus.REFUNDED:
            self.refunded_at = datetime.now()

    def to_dict(self) -> dict:
        return _serialize(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def save_to_vault(self, vault_path: Path) -> Path:
        status_dir = vault_path / "financials" / "payments" / self.status.value
        status_dir.mkdir(parents=True, exist_ok=True)
        file_path = status_dir / f"{self.payment_id}.json"
        file_path.write_text(self.to_json(), encoding="utf-8")
        return file_path

    @classmethod
    def from_dict(cls, data: dict) -> "Payment":
        return cls(
            payment_id=data.get("payment_id", _generate_id("PAY")),
            invoice_id=data["invoice_id"],
            client_id=data["client_id"],
            amount=Decimal(str(data["amount"])),
            currency=data.get("currency", "USD"),
            method=PaymentMethod(data["method"]),
            status=PaymentStatus(data.get("status", "pending")),
            transaction_id=data.get("transaction_id", ""),
            gateway_response=data.get("gateway_response", ""),
            fee_amount=Decimal(str(data.get("fee_amount", "0.00"))),
        )

    @classmethod
    def load_from_vault(cls, file_path: Path) -> "Payment":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return cls.from_dict(data)


@dataclass
class Subscription:
    client_id: str
    plan_id: str
    plan_name: str
    amount: Decimal
    currency: str
    billing_cycle: BillingCycle
    start_date: date
    next_billing_date: date
    subscription_id: str = field(default_factory=lambda: _generate_id("SUB"))
    status: SubscriptionStatus = SubscriptionStatus.TRIAL
    end_date: Optional[date] = None
    auto_renew: bool = True
    cancelled_at: Optional[datetime] = None
    cancellation_reason: str = ""
    payment_method: str = ""
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)

    def validate(self) -> list[str]:
        errors = []
        if self.amount <= 0:
            errors.append("Subscription amount must be positive")
        if self.next_billing_date < self.start_date:
            errors.append("Next billing date must be on or after start date")
        return errors

    def transition_to(self, new_status: SubscriptionStatus) -> None:
        allowed = SUBSCRIPTION_TRANSITIONS.get(self.status, [])
        if new_status not in allowed:
            raise InvalidTransitionError(
                f"Cannot transition subscription from {self.status.value} to {new_status.value}"
            )
        self.status = new_status
        self.updated_at = datetime.now()
        if new_status == SubscriptionStatus.CANCELLED:
            self.cancelled_at = datetime.now()

    def calculate_next_billing_date(self) -> date:
        if self.billing_cycle == BillingCycle.MONTHLY:
            return self.next_billing_date + timedelta(days=30)
        elif self.billing_cycle == BillingCycle.QUARTERLY:
            return self.next_billing_date + timedelta(days=90)
        else:  # ANNUALLY
            return self.next_billing_date + timedelta(days=365)

    def to_dict(self) -> dict:
        return _serialize(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def save_to_vault(self, vault_path: Path) -> Path:
        status_dir = vault_path / "subscriptions" / self.status.value
        status_dir.mkdir(parents=True, exist_ok=True)
        file_path = status_dir / f"{self.subscription_id}.json"
        file_path.write_text(self.to_json(), encoding="utf-8")
        return file_path

    @classmethod
    def from_dict(cls, data: dict) -> "Subscription":
        return cls(
            subscription_id=data.get("subscription_id", _generate_id("SUB")),
            client_id=data["client_id"],
            plan_id=data["plan_id"],
            plan_name=data["plan_name"],
            amount=Decimal(str(data["amount"])),
            currency=data.get("currency", "USD"),
            billing_cycle=BillingCycle(data["billing_cycle"]),
            start_date=date.fromisoformat(data["start_date"])
            if isinstance(data["start_date"], str)
            else data["start_date"],
            next_billing_date=date.fromisoformat(data["next_billing_date"])
            if isinstance(data["next_billing_date"], str)
            else data["next_billing_date"],
            status=SubscriptionStatus(data.get("status", "trial")),
            auto_renew=data.get("auto_renew", True),
        )

    @classmethod
    def load_from_vault(cls, file_path: Path) -> "Subscription":
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return cls.from_dict(data)


@dataclass
class ApprovalRecord:
    approver_id: str
    approval_time: datetime
    comments: str = ""


@dataclass
class Approval:
    requestor: str
    approver: str
    request_type: ApprovalType
    business_justification: str
    risk_level: RiskLevel
    required_approvals: int = 1
    approval_id: str = field(default_factory=lambda: _generate_id("APR"))
    status: ApprovalStatus = ApprovalStatus.PENDING
    financial_impact: Decimal = Decimal("0.00")
    requested_at: datetime = field(default_factory=datetime.now)
    expires_at: datetime = field(default_factory=lambda: datetime.now() + timedelta(hours=24))
    approvals_received: list[ApprovalRecord] = field(default_factory=list)

    def is_expired(self) -> bool:
        return datetime.now() > self.expires_at and self.status == ApprovalStatus.PENDING

    def approve(self, approver_id: str, comments: str = "") -> bool:
        if self.is_expired():
            self.status = ApprovalStatus.EXPIRED
            return False
        self.approvals_received.append(
            ApprovalRecord(
                approver_id=approver_id,
                approval_time=datetime.now(),
                comments=comments,
            )
        )
        if len(self.approvals_received) >= self.required_approvals:
            self.status = ApprovalStatus.APPROVED
            return True
        return False

    def reject(self, approver_id: str, comments: str = "") -> None:
        self.approvals_received.append(
            ApprovalRecord(
                approver_id=approver_id,
                approval_time=datetime.now(),
                comments=comments,
            )
        )
        self.status = ApprovalStatus.REJECTED

    def to_dict(self) -> dict:
        return _serialize(self)

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)

    def save_to_vault(self, vault_path: Path) -> Path:
        status_dir = vault_path / "governance" / "approvals" / self.status.value
        status_dir.mkdir(parents=True, exist_ok=True)
        file_path = status_dir / f"{self.approval_id}.json"
        file_path.write_text(self.to_json(), encoding="utf-8")
        return file_path
