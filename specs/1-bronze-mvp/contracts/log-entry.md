# Contract: Log Entry (Daily Log File)

**Version**: 1.0
**Date**: 2026-01-20

## Overview

Daily log files provide a chronological audit trail of all system actions. One file per day, stored in the `/Logs/` folder.

## File Location

```
/Logs/YYYY-MM-DD.md
```

**Examples**:
- `/Logs/2026-01-20.md`
- `/Logs/2026-01-21.md`

## File Structure

```markdown
# Log: YYYY-MM-DD

## Summary

- **Tasks Processed**: {count}
- **Emails Detected**: {count}
- **Errors**: {count}
- **Start Time**: {time}
- **Last Activity**: {time}

---

## HH:MM:SS — {Event Type}

{Event details as bullet list}

---

[More entries...]

---

*Auto-generated log. Do not edit.*
```

## Entry Types

### 1. System Start

```markdown
## 06:05:12 — System Start

- **Event**: Brain loop initiated
- **Vault Status**: {n} tasks in Needs_Action, {n} in In_Progress
```

### 2. Email Check

```markdown
## 06:05:15 — Email Check

- **New Emails**: {count}
- **Tasks Created**: {count}
- **Skipped (duplicates)**: {count}
- **Errors**: {count}
```

### 3. Task Processed

```markdown
## 06:05:20 — Task Processed

- **Task**: {filename}
- **Classification**: {Simple|Sensitive} ({action_type})
- **Action**: {what was done}
- **Outcome**: {result description}
- **Duration**: {seconds}s
```

### 4. Task Moved

```markdown
## 06:05:25 — Task Moved

- **Task**: {filename}
- **From**: {folder}
- **To**: {folder}
- **Reason**: {processing complete|user action|error}
```

### 5. Error

```markdown
## 06:10:05 — Error

- **Type**: {error_type}
- **Context**: {what was happening}
- **Details**: {error message or details}
- **Action**: {what system did in response}
- **Severity**: {Info|Warning|Error|Critical}
```

### 6. System End

```markdown
## 06:15:00 — System End

- **Tasks Processed**: {count}
- **Errors**: {count}
- **Total Duration**: {seconds}s
- **Next Run**: {expected time or "manual"}
```

## Field Specifications

### Timestamps
- Header format: `HH:MM:SS` (24-hour)
- Inline format: `HH:MM AM/PM` or ISO 8601

### Severity Levels
| Level | Meaning | Example |
|-------|---------|---------|
| Info | Normal operation | Email check complete |
| Warning | Non-critical issue | API rate limit, will retry |
| Error | Failed operation | Could not parse email |
| Critical | System-wide issue | Handbook missing |

### Duration
- Format: `{n.n}s` (seconds with one decimal)
- Example: `1.2s`, `0.5s`, `15.3s`

## Daily Summary

The summary section at the top aggregates:
- Total tasks processed (count of "Task Processed" entries)
- Total emails detected (sum of "New Emails" from Email Check entries)
- Total errors (count of Error entries)
- Start time (first entry timestamp)
- Last activity (last entry timestamp)

## File Lifecycle

1. **Creation**: First log entry of the day creates the file
2. **Appending**: New entries appended throughout the day
3. **Summary Update**: Summary section updated with each append
4. **Retention**: Files persist indefinitely (user may archive manually)

## Validation

1. Filename must match `YYYY-MM-DD.md` pattern
2. Timestamps must be valid and chronologically ordered
3. Each entry must have a type header
4. Required fields must be present for each entry type

## Example

```markdown
# Log: 2026-01-20

## Summary

- **Tasks Processed**: 3
- **Emails Detected**: 5
- **Errors**: 1
- **Start Time**: 06:05 AM
- **Last Activity**: 10:45 AM

---

## 06:05:12 — System Start

- **Event**: Brain loop initiated
- **Vault Status**: 2 tasks in Needs_Action, 0 in In_Progress

---

## 06:05:15 — Email Check

- **New Emails**: 3
- **Tasks Created**: 3
- **Skipped (duplicates)**: 0
- **Errors**: 0

---

## 06:05:20 — Task Processed

- **Task**: email_2026-01-20_weekly-report.md
- **Classification**: Simple (summarize)
- **Action**: Generated summary of weekly report email
- **Outcome**: Moved to /Done
- **Duration**: 1.2s

---

## 06:10:05 — Error

- **Type**: API Rate Limit
- **Context**: Fetching email body for msg_id 18d5a2b3c4d5e6f9
- **Details**: Gmail API returned HTTP 429 Too Many Requests
- **Action**: Will retry next cycle
- **Severity**: Warning

---

## 10:45:30 — Task Processed

- **Task**: email_2026-01-20_meeting-request.md
- **Classification**: Simple (categorize)
- **Action**: Categorized as meeting request, noted date/time
- **Outcome**: Moved to /Done
- **Duration**: 0.8s

---

*Auto-generated log. Do not edit.*
```
