# Research: Bronze MVP — Digital FTE Foundation

**Feature**: 1-bronze-mvp
**Date**: 2026-01-20
**Status**: Complete

## Research Questions

### 1. Gmail API Integration

**Question**: How to authenticate and poll Gmail for new emails?

**Decision**: Use Google's official `google-api-python-client` with OAuth2 flow.

**Rationale**:
- Official Google library with good documentation
- OAuth2 is secure and doesn't require storing passwords
- Supports incremental sync to avoid re-fetching all emails

**Alternatives Considered**:
- IMAP: Simpler but less reliable for modern Gmail accounts
- Third-party libraries (yagmail): Less control, dependency risk

**Implementation Notes**:
```python
# Required files (outside vault):
# - credentials.json (from Google Cloud Console)
# - token.json (generated on first auth)

# Key API calls:
# - users().messages().list(userId='me', q='is:unread')
# - users().messages().get(userId='me', id=msg_id)
```

### 2. Email Deduplication

**Question**: How to prevent duplicate task files for the same email?

**Decision**: Maintain `.processed_emails.json` file tracking email IDs.

**Rationale**:
- Simple JSON file, human-readable
- Survives restarts
- Can be manually edited if needed
- Outside vault (not visible in Obsidian)

**Alternatives Considered**:
- SQLite database: Overkill, violates simplicity principle
- Check for existing files by subject: Unreliable, same subjects possible
- Gmail labels: Modifies email state, may not want that

**Implementation Notes**:
```python
# .processed_emails.json format:
{
    "processed_ids": ["msg_id_1", "msg_id_2", ...],
    "last_check": "2026-01-20T10:30:00Z"
}
```

### 3. Task File Naming Convention

**Question**: How to name task files for uniqueness and readability?

**Decision**: `{source}_{date}_{subject-slug}.md`

**Rationale**:
- Source prefix (email, whatsapp) allows filtering
- Date allows chronological sorting
- Subject slug provides context
- .md extension for Obsidian recognition

**Format**: `email_2026-01-20_client-meeting-request.md`

**Slug Rules**:
- Lowercase
- Replace spaces with hyphens
- Remove special characters
- Truncate to 50 chars max
- Add counter if duplicate: `_01`, `_02`

### 4. Polling vs Daemon Architecture

**Question**: How should the email watcher run?

**Decision**: Single script execution via cron/Task Scheduler (polling).

**Rationale**:
- Aligns with constitution (no daemon)
- Simpler to debug and monitor
- No memory leaks from long-running process
- Easy to adjust frequency

**Alternatives Considered**:
- Daemon with sleep loop: More complex, harder to debug
- Gmail Push notifications: Requires public webhook endpoint

**Implementation**:
- Windows: Task Scheduler every 5 minutes
- macOS/Linux: Cron job `*/5 * * * *`

### 5. Handbook Rule Format

**Question**: How should Company_Handbook.md define rules?

**Decision**: YAML frontmatter with simple rule definitions.

**Rationale**:
- YAML is parseable and human-readable
- Obsidian supports frontmatter
- Clear structure for rules

**Format**:
```yaml
---
simple_actions:
  - summarize
  - categorize
  - acknowledge

sensitive_actions:
  - reply
  - forward
  - delete
  - external_action

default_classification: sensitive
---
```

### 6. Dashboard Update Strategy

**Question**: When and how to update Dashboard.md?

**Decision**: Regenerate entirely on each brain loop run.

**Rationale**:
- Simplest approach (no incremental updates)
- Always accurate
- No state to track

**Alternatives Considered**:
- Incremental updates: More complex, risk of drift
- File system watcher: Requires daemon, violates constitution

### 7. Log File Format

**Question**: How to structure daily log files?

**Decision**: Markdown with timestamp headers and structured entries.

**Rationale**:
- Readable in Obsidian
- Searchable
- Chronological

**Format**:
```markdown
# Log: 2026-01-20

## 10:30:15 — Task Processed
- **Task**: email_2026-01-20_client-question.md
- **Action**: Summarized email content
- **Outcome**: Moved to /Done
- **Duration**: 2.3s

## 10:35:22 — Email Check
- **New emails**: 2
- **Created tasks**: 2
- **Errors**: 0
```

### 8. Error Handling Strategy

**Question**: How to handle errors without crashing?

**Decision**: Log all errors, continue processing other tasks, never crash.

**Rationale**:
- Autonomous system must be resilient
- Audit trail for debugging
- CEO shouldn't need to restart system

**Error Categories**:
1. **Recoverable**: Log warning, continue (e.g., single email parse failure)
2. **Retriable**: Log, wait, retry next cycle (e.g., API rate limit)
3. **Fatal**: Log error, stop processing, alert in Dashboard (e.g., handbook missing)

## Open Questions — Resolved

| Question | From | Resolution |
|----------|------|------------|
| Email scope | Constitution | Start with ALL inbox emails; no filtering in Bronze |
| Cron frequency | Constitution | 5 minutes confirmed acceptable |
| MCP setup | Constitution | Deferred to Silver (not needed for Bronze) |
| WhatsApp approach | Constitution | Deferred to Silver |

## Dependencies Confirmed

| Dependency | Version | Purpose |
|------------|---------|---------|
| Python | 3.11+ | Runtime |
| google-api-python-client | ^2.0 | Gmail API |
| google-auth-oauthlib | ^1.0 | OAuth2 flow |
| python-dotenv | ^1.0 | Environment variables |
| pytest | ^7.0 | Testing |

## Next Steps

Research complete. Proceed to Phase 1: Data Model and Contracts.
