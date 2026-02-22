# Contract: Company_Handbook.md

**Version**: 1.0
**Date**: 2026-01-20

## Overview

The Company Handbook defines rules governing Claude's autonomous behavior. It MUST be read before processing any task. If missing or invalid, the system MUST NOT process tasks.

## File Location

```
/Company_Handbook.md
```

## File Structure

### Frontmatter (YAML) — Machine-Readable Rules

```yaml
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
```

### Body — Human-Readable Documentation

```markdown
# Company Handbook

## Overview

This handbook defines the rules for autonomous AI behavior...

## Action Classifications

### Simple Actions (Auto-Execute)
[List and explain each simple action]

### Sensitive Actions (Require Approval)
[List and explain each sensitive action]

## Default Behavior
[Explain default classification]

## Emergency Stop
[List conditions that halt processing]

---
*Version X.X | Last Updated: YYYY-MM-DD*
```

## Frontmatter Specification

### simple_actions
- Type: List of strings
- Required: Yes
- Purpose: Actions the AI MAY execute without approval
- Default values for Bronze:
  - `summarize` — Create content summaries
  - `categorize` — Tag or label content
  - `acknowledge` — Note message receipt (internal)
  - `read` — Parse and extract information
  - `note` — Add internal notes

### sensitive_actions
- Type: List of strings
- Required: Yes
- Purpose: Actions that MUST require human approval
- Default values:
  - `reply` — Send external responses
  - `forward` — Share with others
  - `delete` — Permanent removal
  - `send` — External communication
  - `external_action` — Affects outside systems
  - `payment` — Financial transactions
  - `schedule` — Calendar/commitment changes

### default_classification
- Type: String enum
- Required: Yes
- Values: `simple` or `sensitive`
- Purpose: Classification for unlisted actions
- Recommended: `sensitive` (fail-safe)

## Validation Rules

1. YAML frontmatter must be valid
2. `simple_actions` must be a non-empty list
3. `sensitive_actions` must be a non-empty list
4. Lists must not overlap (no action in both)
5. `default_classification` must be exactly `simple` or `sensitive`

## Classification Algorithm

```python
def classify_action(action: str, handbook: dict) -> str:
    if action in handbook['simple_actions']:
        return 'simple'
    elif action in handbook['sensitive_actions']:
        return 'sensitive'
    else:
        return handbook['default_classification']
```

## Error Handling

| Condition | System Behavior |
|-----------|-----------------|
| Handbook missing | HALT — Log error, do not process tasks |
| Invalid YAML | HALT — Log parse error, do not process tasks |
| Missing required field | HALT — Log validation error |
| Overlap in action lists | WARN — Use first match (simple_actions takes precedence) |

## Modification

The handbook can be modified by the user at any time:
- Changes take effect on next brain loop execution
- No restart required
- Version number should be incremented manually

## Example

```markdown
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
```
