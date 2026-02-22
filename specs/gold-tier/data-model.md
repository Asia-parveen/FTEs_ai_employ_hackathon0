# Data Model: Gold Tier AI Employee

## Overview
This document defines the data models for the Gold Tier AI Employee system based on the entities and relationships extracted from the feature specification.

## Core Entities

### Invoice Entity
**Location**: `/vault/financials/invoices/`

```yaml
{
  "invoice_id": "string (required)",           # Unique identifier for the invoice
  "client_id": "string (required)",            # Reference to client
  "client_name": "string (required)",          # Client name for display
  "amount": "decimal (required)",              # Total invoice amount
  "currency": "string (required)",             # Currency code (USD, EUR, etc.)
  "due_date": "date (required)",               # Payment due date
  "issue_date": "date (required)",             # Invoice issue date
  "status": "enum[draft|sent|paid|overdue|cancelled|disputed] (required)",
  "payment_terms": "string",                   # Payment terms (e.g., Net 30)
  "created_at": "datetime (required)",         # Timestamp of creation
  "updated_at": "datetime (required)",         # Timestamp of last update
  "last_reminder_sent": "datetime",            # Last reminder notification sent
  "line_items": [                              # Array of invoice line items
    {
      "item_id": "string (required)",
      "description": "string (required)",
      "quantity": "integer (required)",
      "unit_price": "decimal (required)",
      "total_amount": "decimal (required)"
    }
  ],
  "tax_amount": "decimal",                     # Calculated tax amount
  "total_amount": "decimal (required)",        # Final total including taxes
  "notes": "string",                           # Additional notes
  "payment_reference": "string"                # Reference for payment tracking
}
```

**State Transitions**:
- `draft` → `sent` → `paid`
- `draft` → `sent` → `overdue` → `paid`
- `draft` → `sent` → `overdue` → `cancelled`
- `draft` → `sent` → `overdue` → `disputed`

### Payment Entity
**Location**: `/vault/financials/payments/`

```yaml
{
  "payment_id": "string (required)",           # Unique identifier for the payment
  "invoice_id": "string (required)",           # Reference to associated invoice
  "client_id": "string (required)",            # Reference to client
  "amount": "decimal (required)",              # Payment amount
  "currency": "string (required)",             # Currency code
  "method": "enum[credit_card|bank_transfer|paypal|check|other] (required)",
  "status": "enum[pending|processing|completed|failed|refunded|cancelled] (required)",
  "transaction_id": "string",                  # External transaction identifier
  "gateway_response": "string",                # Response from payment gateway
  "processed_at": "datetime",                  # When payment was processed
  "processed_by": "string",                    # Who/what processed the payment
  "refunded_at": "datetime",                   # When refunded (if applicable)
  "refund_reason": "string",                   # Reason for refund (if applicable)
  "fee_amount": "decimal",                     # Processing fees
  "net_amount": "decimal"                      # Amount after fees
}
```

**State Transitions**:
- `pending` → `processing` → `completed`
- `pending` → `processing` → `failed` → `refunded`
- `pending` → `processing` → `failed` → `cancelled`

### Subscription Entity
**Location**: `/vault/subscriptions/`

```yaml
{
  "subscription_id": "string (required)",      # Unique identifier for subscription
  "client_id": "string (required)",            # Reference to client
  "plan_id": "string (required)",              # Reference to subscription plan
  "plan_name": "string (required)",            # Name of the subscription plan
  "status": "enum[active|trial|suspended|cancelled|expired] (required)",
  "start_date": "date (required)",             # When subscription started
  "next_billing_date": "date (required)",      # Next scheduled billing date
  "end_date": "date",                          # End date (if applicable)
  "billing_cycle": "enum[monthly|quarterly|annually] (required)",
  "amount": "decimal (required)",              # Billing amount
  "currency": "string (required)",             # Currency code
  "auto_renew": "boolean (required)",          # Whether subscription auto-renews
  "created_at": "datetime (required)",         # Timestamp of creation
  "updated_at": "datetime (required)",         # Timestamp of last update
  "cancelled_at": "datetime",                  # When cancelled (if applicable)
  "cancellation_reason": "string",             # Reason for cancellation
  "payment_method": "string"                   # Payment method used
}
```

**State Transitions**:
- `trial` → `active` → `suspended` → `active`
- `trial` → `active` → `suspended` → `cancelled`
- `trial` → `active` → `suspended` → `expired`
- `trial` → `active` → `cancelled`

### Client Communication Entity
**Location**: `/vault/communications/`

```yaml
{
  "communication_id": "string (required)",     # Unique identifier for communication
  "client_id": "string (required)",            # Reference to client
  "channel": "enum[email|phone|chat|social_media|other] (required)",
  "direction": "enum[inbound|outbound] (required)",
  "category": "enum[general|support|sales|complaint|feedback] (required)",
  "priority": "enum[low|normal|high|urgent] (required)",
  "status": "enum[received|pending|in_progress|completed|escalated] (required)",
  "subject": "string (required)",              # Subject of communication
  "content": "string (required)",              # Content of communication
  "timestamp": "datetime (required)",          # When communication occurred
  "escalation_level": "integer",               # Current escalation level
  "assigned_to": "string",                     # Who is handling the communication
  "resolution_time": "duration",               # Time taken to resolve
  "satisfaction_score": "integer"              # Satisfaction rating (if applicable)
}
```

### Approval Entity
**Location**: `/vault/governance/approvals/`

```yaml
{
  "approval_id": "string (required)",          # Unique identifier for approval
  "requestor": "string (required)",            # Who requested the approval
  "approver": "string (required)",             # Who should approve
  "request_type": "enum[financial|operational|policy] (required)",
  "business_justification": "string (required)", # Justification for the request
  "financial_impact": "decimal",               # Financial impact amount
  "risk_level": "enum[low|medium|high] (required)",
  "required_approvals": "integer (required)",  # Number of approvals needed
  "requested_at": "datetime (required)",       # When request was made
  "expires_at": "datetime (required)",         # When approval expires
  "status": "enum[pending|approved|rejected|expired] (required)",
  "approvals_received": [                      # Array of received approvals
    {
      "approver_id": "string (required)",
      "approval_time": "datetime (required)",
      "comments": "string"
    }
  ]
}
```

## Vault Folder Structure

```
/vault/
├── /financials/
│   ├── /invoices/
│   │   ├── /draft/                 # Draft invoices
│   │   ├── /sent/                  # Sent invoices awaiting payment
│   │   ├── /paid/                  # Paid invoices
│   │   ├── /overdue/               # Overdue invoices
│   │   └── /cancelled/             # Cancelled invoices
│   ├── /payments/
│   │   ├── /pending/               # Pending payments
│   │   ├── /processing/            # Payments being processed
│   │   ├── /completed/             # Successfully completed payments
│   │   ├── /failed/                # Failed payments
│   │   ├── /refunded/              # Refunded payments
│   │   └── /cancelled/             # Cancelled payments
│   └── /reconciliation/
│       ├── /daily/                 # Daily reconciliation reports
│       ├── /monthly/               # Monthly reconciliation reports
│       └── /reports/               # Other reconciliation reports
├── /communications/
│   ├── /emails/
│   │   ├── /incoming/              # Incoming emails
│   │   ├── /outgoing/              # Outgoing emails
│   │   ├── /archived/              # Archived emails
│   │   └── /escalated/             # Emails requiring escalation
│   ├── /social_media/
│   │   ├── /posts/                 # Scheduled/posted social media content
│   │   ├── /comments/              # Comments on social media
│   │   ├── /mentions/              # Mentions of the brand
│   │   └── /engagements/           # Social media engagement data
│   └── /client_records/
│       ├── /active/                # Active client records
│       ├── /inactive/              # Inactive client records
│       └── /sensitive/             # Sensitive client information
├── /subscriptions/
│   ├── /active/                    # Active subscriptions
│   ├── /trial/                     # Trial subscriptions
│   ├── /suspended/                 # Suspended subscriptions
│   ├── /cancelled/                 # Cancelled subscriptions
│   └── /billing/
│       ├── /pending/               # Pending billing events
│       ├── /successful/            # Successful billing events
│       ├── /failed/                # Failed billing events
│       └── /adjustments/           # Billing adjustments
└── /audit_logs/
    ├── /daily/                     # Daily audit logs
    ├── /weekly/                    # Weekly audit logs
    ├── /critical/                  # Critical event audit logs
    └── /security/                  # Security-related audit logs
```

## Relationships

### Invoice-Payment Relationship
- One-to-many: One invoice can have multiple payment attempts (in case of failures)
- Foreign key: `invoice_id` in Payment entity references Invoice entity

### Client-Entity Relationships
- One-to-many: One client can have multiple invoices, payments, subscriptions, and communications
- Foreign key: `client_id` in Invoice, Payment, Subscription, and Communication entities

### Subscription-Plan Relationship
- Many-to-one: Multiple subscriptions can reference the same plan
- Foreign key: `plan_id` in Subscription entity

## Validation Rules

### Invoice Validation
- Amount must be positive
- Due date must be after issue date
- Line item quantities must be positive
- Line item unit prices must be non-negative
- Total amount must equal sum of line item totals plus tax

### Payment Validation
- Amount must match associated invoice amount
- Payment method must be valid enum value
- Status transitions must follow defined rules
- Transaction ID required for completed payments

### Subscription Validation
- Start date must be before next billing date
- Billing cycle must be valid enum value
- Amount must be positive
- Auto-renew flag must be boolean

### Communication Validation
- Channel must be valid enum value
- Direction must be valid enum value
- Priority must be valid enum value
- Timestamp must be current or past

## Indexing Strategy

### Primary Indexes
- `invoice_id` for Invoice entity
- `payment_id` for Payment entity
- `subscription_id` for Subscription entity
- `communication_id` for Communication entity
- `approval_id` for Approval entity

### Secondary Indexes
- `client_id` on all entities for client-based queries
- `status` on Invoice, Payment, and Subscription for status-based queries
- `timestamp` on Communication for chronological queries
- `created_at` on all entities for temporal queries

## Backup and Archival Strategy

### Daily Backups
- Full backup of all vault data
- Encrypted with AES-256
- Stored in geographically distributed locations

### Archive Policy
- Communications older than 7 years moved to long-term storage
- Completed invoices and payments older than 10 years archived
- Audit logs older than 5 years moved to archival storage
- Subscriptions cancelled more than 3 years ago archived

## Data Lifecycle Management

### Invoice Lifecycle
1. Created as `draft` in `/vault/financials/invoices/draft/`
2. Moved to `/vault/financials/invoices/sent/` when sent
3. Moved to `/vault/financials/invoices/paid/` when paid
4. May transition to `overdue`, `cancelled`, or `disputed` states

### Payment Lifecycle
1. Created as `pending` in `/vault/financials/payments/pending/`
2. Moved to `/vault/financials/payments/processing/` when processing
3. Moved to `/vault/financials/payments/completed/` when successful
4. May transition to `failed`, `refunded`, or `cancelled` states

### Subscription Lifecycle
1. Created as `trial` or `active` in `/vault/subscriptions/active/`
2. Moved to `/vault/subscriptions/suspended/` when suspended
3. Moved to `/vault/subscriptions/cancelled/` when cancelled
4. May transition to `expired` state