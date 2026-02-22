# Implementation Plan: Bronze MVP — Digital FTE Foundation

**Branch**: `1-bronze-mvp` | **Date**: 2026-01-20 | **Spec**: [spec.md](./spec.md)
**Input**: Feature specification from `/specs/1-bronze-mvp/spec.md`

## Summary

Build the foundational Digital FTE system: an Obsidian vault structure with task folders, a Gmail email watcher that creates task files, a Claude brain loop that processes simple tasks autonomously following handbook rules, and comprehensive logging for audit trails.

## Technical Context

**Language/Version**: Python 3.11+
**Primary Dependencies**: google-api-python-client (Gmail API), python-dotenv (env vars), pathlib (file ops)
**Storage**: Local file system (Obsidian vault = markdown files)
**Testing**: pytest with file system fixtures
**Target Platform**: Windows/macOS/Linux local machine
**Project Type**: Single CLI-based project
**Performance Goals**: Process emails within 10 minutes of arrival (5-min polling)
**Constraints**: No external database, no web server, no daemon processes
**Scale/Scope**: Single user, single Gmail account, ~50-100 emails/day max

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Requirement | Status | Notes |
|-----------|-------------|--------|-------|
| I. Simplicity First | Simplest working implementation | PASS | File-based, no database, no web UI |
| II. Incremental Build | Bronze before Silver | PASS | Only Bronze features, Silver explicitly out of scope |
| III. HITL Safety | Sensitive actions require approval | PASS | Bronze only processes "simple" tasks; sensitive tasks wait for Silver |
| IV. File-Based State | Markdown = state, no hidden DB | PASS | All state in vault folders |
| V. Completion-Driven | Loop until /Done | PASS | Brain loop continues until task files reach /Done |

**All gates PASS** — proceed to Phase 0.

## Project Structure

### Documentation (this feature)

```text
specs/1-bronze-mvp/
├── spec.md              # Feature specification
├── plan.md              # This file
├── research.md          # Phase 0 output
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output (file formats)
│   ├── task-file.md
│   ├── dashboard.md
│   ├── handbook.md
│   └── log-entry.md
└── checklists/
    └── requirements.md  # Spec validation checklist
```

### Source Code (repository root)

```text
src/
├── vault/               # Vault initialization and structure
│   ├── __init__.py
│   ├── init_vault.py    # Create vault folders and template files
│   └── templates/       # Dashboard.md, Company_Handbook.md templates
│
├── watchers/            # External event detection
│   ├── __init__.py
│   ├── email_watcher.py # Gmail API integration
│   └── base_watcher.py  # Abstract watcher interface (for Silver extensibility)
│
├── brain/               # Claude processing logic
│   ├── __init__.py
│   ├── processor.py     # Main brain loop
│   ├── classifier.py    # Simple vs sensitive classification
│   └── handbook.py      # Handbook parser
│
├── logging/             # Audit trail
│   ├── __init__.py
│   └── logger.py        # Daily log file management
│
├── dashboard/           # Dashboard updates
│   ├── __init__.py
│   └── updater.py       # Count files, update Dashboard.md
│
└── main.py              # Entry point

tests/
├── unit/
│   ├── test_vault_init.py
│   ├── test_classifier.py
│   ├── test_handbook.py
│   └── test_logger.py
├── integration/
│   ├── test_email_watcher.py
│   └── test_brain_loop.py
└── fixtures/
    ├── sample_emails/
    └── sample_vault/
```

**Structure Decision**: Single project layout with clear separation: `vault/` for structure, `watchers/` for input, `brain/` for processing, `logging/` for audit, `dashboard/` for status. This maps directly to the 4-layer architecture (Brain, Memory, Senses, Hands — though Hands is deferred to Silver).

## Complexity Tracking

No violations — design follows simplest path:
- No database (files only)
- No web server (CLI only)
- No daemon (polling script)
- No abstractions beyond minimal interfaces

## Phase 0: Research Summary

See [research.md](./research.md) for full details.

### Key Decisions

| Topic | Decision | Rationale |
|-------|----------|-----------|
| Gmail API Auth | OAuth2 with credentials.json + token.json | Standard Google approach; credentials outside vault |
| Email Deduplication | Track processed email IDs in `.processed_emails.json` | Simple JSON file, survives restarts |
| Polling Mechanism | Single script run via cron/Task Scheduler | Simpler than daemon; aligns with constitution |
| Task File Naming | `email_{date}_{subject-slug}.md` | Human-readable, sortable, unique |
| Dashboard Update | Regenerate on each brain run | Simple; no incremental update complexity |
| Log Format | Markdown with timestamp headers | Human-readable in Obsidian |

### Open Questions Resolved

| Question | Resolution |
|----------|------------|
| Email scope | Start with ALL emails from inbox; filtering is future enhancement |
| Cron frequency | 5 minutes confirmed acceptable |

## Phase 1: Design Artifacts

### Data Model

See [data-model.md](./data-model.md) for entity definitions.

### File Contracts

See `/contracts/` folder for file format specifications:
- `task-file.md` — Structure of task files in workflow folders
- `dashboard.md` — Dashboard.md format
- `handbook.md` — Company_Handbook.md format
- `log-entry.md` — Daily log file format

### Quickstart

See [quickstart.md](./quickstart.md) for setup and usage instructions.

## Implementation Phases

### Phase 1: Setup (Foundation)
- T001: Create project structure with pyproject.toml
- T002: Initialize vault folders and template files
- T003: Create Dashboard.md template
- T004: Create Company_Handbook.md with default rules

### Phase 2: Email Watcher
- T005: Implement Gmail API authentication
- T006: Implement email polling and task file creation
- T007: Implement deduplication with .processed_emails.json
- T008: Add error handling and logging for watcher

### Phase 3: Brain Loop
- T009: Implement handbook parser
- T010: Implement task classifier (simple vs sensitive)
- T011: Implement brain processor (read → classify → process → move)
- T012: Implement completion note appending

### Phase 4: Logging & Dashboard
- T013: Implement daily log file creation and writing
- T014: Implement dashboard updater (count files, write Dashboard.md)

### Phase 5: Integration & Polish
- T015: Create main.py entry point
- T016: Integration testing with sample vault
- T017: Documentation and quickstart validation

## Dependencies

```
[tool.poetry.dependencies]
python = "^3.11"
google-api-python-client = "^2.0"
google-auth-httplib2 = "^0.1"
google-auth-oauthlib = "^1.0"
python-dotenv = "^1.0"

[tool.poetry.group.dev.dependencies]
pytest = "^7.0"
pytest-cov = "^4.0"
```

## Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| Gmail API rate limits | Email detection delays | Exponential backoff; 5-min polling already conservative |
| Large email bodies | Memory/storage issues | Truncate at 10KB with "[truncated]" marker |
| Concurrent runs | Duplicate processing | Lock file or single-instance check |
| OAuth token expiry | Watcher stops working | Auto-refresh token; log warning if refresh fails |

## Post-Phase 1 Constitution Re-Check

| Principle | Status | Evidence |
|-----------|--------|----------|
| I. Simplicity First | PASS | No database, no web server, minimal dependencies |
| II. Incremental Build | PASS | Bronze only; Silver features not designed |
| III. HITL Safety | PASS | Simple tasks only; handbook governs classification |
| IV. File-Based State | PASS | All state in markdown files within vault |
| V. Completion-Driven | PASS | Brain loop processes until /Done |

**Design approved** — ready for `/sp.tasks`.
