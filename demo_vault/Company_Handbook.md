---
simple_actions:
  - summarize
  - categorize
  - acknowledge
  - read
  - note

sensitive_actions:
  - reply
  - forward
  - delete
  - send
  - external_action
  - payment
  - schedule

default_classification: sensitive
---

# Company Handbook

## Overview

This handbook defines the rules for autonomous AI behavior. The AI MUST read this file before processing any task.

## Action Classifications

### Simple Actions (Auto-Execute)

The AI MAY execute these actions without human approval:

1. **Summarize**: Create a summary of email/message content
2. **Categorize**: Tag or label content by type/priority
3. **Acknowledge**: Note that a message was received (internal only)
4. **Read**: Parse and extract information
5. **Note**: Add internal notes to task files

### Sensitive Actions (Require Approval)

The AI MUST NOT execute these actions without explicit human approval:

1. **Reply**: Send any response to external parties
2. **Forward**: Share content with others
3. **Delete**: Remove any content permanently
4. **Send**: Transmit any external communication
5. **External Action**: Any action affecting systems outside the vault
6. **Payment**: Any financial transaction
7. **Schedule**: Any calendar or commitment changes

## Default Behavior

If an action is not listed above, classify as **SENSITIVE** and require approval.

## Emergency Stop

If the AI encounters any of these conditions, STOP processing immediately:
- Handbook file is missing or corrupted
- Action classification is ambiguous
- Task involves financial amounts > $0
- Task involves personal/sensitive data

---
*Version 1.0 | Last Updated: 2026-01-20*
