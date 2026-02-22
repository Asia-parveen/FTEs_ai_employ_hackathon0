# Contract: Task File

**Version**: 1.0
**Date**: 2026-01-20

## Overview

A Task File is a markdown file representing a unit of work. Its location in the vault folder structure indicates its current state.

## File Location

| Folder | State Meaning |
|--------|---------------|
| `/Needs_Action/` | Awaiting processing |
| `/In_Progress/` | Currently being worked on |
| `/Pending_Approval/` | Plan created, waiting for human approval (Silver) |
| `/Approved/` | Human approved, ready to execute (Silver) |
| `/Done/` | Completed |

## Filename Format

```
{source}_{date}_{subject-slug}.md
```

**Examples**:
- `email_2026-01-20_client-meeting-request.md`
- `email_2026-01-20_invoice-question.md`
- `whatsapp_2026-01-20_team-update.md` (Silver)

**Slug Rules**:
- Lowercase only
- Spaces → hyphens
- Remove: `! @ # $ % ^ & * ( ) [ ] { } | \ / : ; " ' < > , . ?`
- Max 50 characters
- Duplicate handling: append `_01`, `_02`, etc.

## File Structure

### Frontmatter (YAML)

```yaml
---
source: email
source_id: 18d5a2b3c4d5e6f7
from: sender@example.com
subject: Original Email Subject
received: 2026-01-20T10:30:00Z
created: 2026-01-20T10:35:00Z
status: needs_action
---
```

| Field | Type | Required | Values |
|-------|------|----------|--------|
| source | string | Yes | `email`, `whatsapp` |
| source_id | string | Yes | Unique ID from source |
| from | string | Yes | Sender email/phone |
| subject | string | Yes | Message subject |
| received | ISO 8601 | Yes | Original message time |
| created | ISO 8601 | Yes | Task file creation time |
| status | enum | Yes | `needs_action`, `in_progress`, `pending_approval`, `approved`, `done` |

### Body

```markdown
# Email: Original Email Subject

**From**: sender@example.com
**Date**: 2026-01-20 10:30 AM

## Content

[Original message content]

[If truncated: content ends with "[truncated - original message exceeded 10KB]"]

---

## Processing Notes

[Added after processing]

- **Processed**: 2026-01-20T10:40:00Z
- **Action**: [What was done]
- **Outcome**: [Result description]
```

## Validation

1. Frontmatter must be valid YAML
2. All required fields must be present
3. `status` must match folder location
4. `source_id` must be unique across all task files
5. Dates must be valid ISO 8601 format

## State Transitions

```
                    ┌─────────────────┐
                    │  needs_action   │
                    └────────┬────────┘
                             │
              ┌──────────────┼──────────────┐
              │              │              │
              ▼              │              ▼
    ┌─────────────────┐      │    ┌─────────────────┐
    │  in_progress    │      │    │      done       │
    └────────┬────────┘      │    └─────────────────┘
             │               │    (simple tasks skip
             ▼               │     in_progress)
    ┌─────────────────┐      │
    │      done       │◄─────┘
    └─────────────────┘
```

## Example

```markdown
---
source: email
source_id: 18d5a2b3c4d5e6f7
from: client@example.com
subject: Question about project timeline
received: 2026-01-20T10:30:00Z
created: 2026-01-20T10:35:12Z
status: done
---

# Email: Question about project timeline

**From**: client@example.com
**Date**: 2026-01-20 10:30 AM

## Content

Hi,

I wanted to check on the timeline for the project we discussed last week.
When do you expect to have the first draft ready?

Thanks,
Client Name

---

## Processing Notes

- **Processed**: 2026-01-20T10:40:05Z
- **Action**: Summarized content
- **Outcome**: Client asking about project timeline, wants first draft ETA. Informational only, no action required in Bronze.
```
