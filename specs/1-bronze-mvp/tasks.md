---
description: "Task list for Bronze MVP — Digital FTE Foundation"
---

# Tasks: Bronze MVP — Digital FTE Foundation

**Input**: Design documents from `/specs/1-bronze-mvp/`
**Prerequisites**: plan.md (required), spec.md (required), data-model.md, contracts/, research.md, quickstart.md

**Tests**: Not explicitly requested in spec — test tasks omitted. Add via `/sp.tasks --tdd` if needed.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story?] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3, US4, US5, US6)
- Include exact file paths in descriptions

## Path Conventions

- **Single project**: `src/`, `tests/` at repository root
- Paths shown below follow plan.md structure

---

## Phase 1: Setup (Project Initialization)

**Purpose**: Create project structure and dependencies

- [x] T001 Create pyproject.toml with Python 3.11+ and dependencies (google-api-python-client, google-auth-oauthlib, python-dotenv, pytest)
- [x] T002 [P] Create src/ directory structure per plan.md (vault/, watchers/, brain/, logging/, dashboard/)
- [x] T003 [P] Create __init__.py files for all packages (src/vault/, src/watchers/, src/brain/, src/logging/, src/dashboard/)
- [x] T004 [P] Create .env.example with required environment variables (VAULT_PATH, GMAIL_CREDENTIALS_PATH, GMAIL_TOKEN_PATH, POLLING_INTERVAL_MINUTES)
- [x] T005 [P] Create .gitignore for Python project (credentials.json, token.json, .env, __pycache__, .processed_emails.json)

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core infrastructure that MUST be complete before ANY user story can be implemented

**CRITICAL**: No user story work can begin until this phase is complete

- [x] T006 Create vault initialization module in src/vault/init_vault.py (create folders: Needs_Action, In_Progress, Pending_Approval, Approved, Done, Logs)
- [x] T007 [P] Create Dashboard.md template in src/vault/templates/Dashboard.md per contracts/dashboard.md spec
- [x] T008 [P] Create Company_Handbook.md template in src/vault/templates/Company_Handbook.md per contracts/handbook.md spec with default simple/sensitive action lists
- [x] T009 Create handbook parser in src/brain/handbook.py (load YAML frontmatter, validate required fields, return action classifications)
- [x] T010 [P] Create base logger module in src/logging/logger.py (create daily log file, append entries with timestamps per contracts/log-entry.md)
- [x] T011 Create config loader in src/config.py (load .env, validate required paths exist, return config object)

**Checkpoint**: Foundation ready — user story implementation can now begin

---

## Phase 3: User Story 1 — CEO Receives Email Notification (Priority: P1)

**Goal**: Emails automatically detected and converted to task files in /Needs_Action/

**Independent Test**: Send test email to monitored inbox. Verify task file appears in /Needs_Action/ within polling interval.

### Implementation for User Story 1

- [x] T012 [US1] Create Gmail authentication module in src/watchers/gmail_auth.py (OAuth2 flow, credentials.json → token.json, auto-refresh)
- [x] T013 [US1] Create email fetcher in src/watchers/email_fetcher.py (list unread emails, get email details: id, from, subject, date, body)
- [x] T014 [US1] Create task file creator in src/watchers/task_creator.py (convert email to markdown per contracts/task-file.md, generate slug filename, truncate body at 10KB)
- [x] T015 [US1] Create deduplication tracker in src/watchers/dedup.py (load/save .processed_emails.json, check if email_id already processed)
- [x] T016 [US1] Create email watcher orchestrator in src/watchers/email_watcher.py (authenticate → fetch emails → filter duplicates → create task files → update tracker → log activity)
- [x] T017 [US1] Add error handling to email watcher (catch API errors, log warnings, continue without crashing)

**Checkpoint**: User Story 1 complete — emails now create task files automatically

---

## Phase 4: User Story 2 — CEO Reviews Tasks on Dashboard (Priority: P1)

**Goal**: Dashboard.md shows accurate task counts and recent activity

**Independent Test**: Create sample task files in folders. Open Dashboard.md. Verify counts match.

### Implementation for User Story 2

- [x] T018 [US2] Create folder counter in src/dashboard/counter.py (count .md files in each workflow folder)
- [x] T019 [US2] Create recent activity extractor in src/dashboard/activity.py (read today's log file, extract last 10 events)
- [x] T020 [US2] Create health status checker in src/dashboard/health.py (check last email poll time from .processed_emails.json, count today's errors)
- [x] T021 [US2] Create dashboard updater in src/dashboard/updater.py (regenerate Dashboard.md with counts, activity, health per contracts/dashboard.md)

**Checkpoint**: User Story 2 complete — Dashboard shows accurate system state

---

## Phase 5: User Story 3 — Claude Processes Simple Task Automatically (Priority: P1)

**Goal**: Simple tasks in /Needs_Action/ are processed and moved to /Done/ with completion notes

**Independent Test**: Create task file with summarization request. Run brain loop. Verify file moves to /Done/ with summary appended.

### Implementation for User Story 3

- [x] T022 [US3] Create task classifier in src/brain/classifier.py (analyze task content, determine required action type, classify as simple/sensitive using handbook rules)
- [x] T023 [US3] Create task processor in src/brain/processor.py (read task file, classify action, for simple tasks: generate response, append processing notes)
- [x] T024 [US3] Create file mover in src/brain/file_ops.py (move task file between folders, update status in frontmatter)
- [x] T025 [US3] Create brain loop orchestrator in src/brain/brain_loop.py (load handbook → scan /Needs_Action/ → for each task: classify → process simple tasks → move to /Done/ → log action)
- [x] T026 [US3] Add completion note formatting in src/brain/file_ops.py (generate "Processing Notes" section with timestamp, action, outcome per contracts/task-file.md)

**Checkpoint**: User Story 3 complete — simple tasks are automatically processed

---

## Phase 6: User Story 4 — Claude Follows Company Handbook Rules (Priority: P2)

**Goal**: Handbook rules correctly determine what is auto-executed vs deferred

**Independent Test**: Modify handbook to change a rule. Process task. Verify classification changes accordingly.

### Implementation for User Story 4

- [ ] T027 [US4] Enhance handbook parser in src/brain/handbook.py (add validation for no overlap between simple/sensitive lists, handle missing handbook error)
- [ ] T028 [US4] Create handbook validation in src/brain/handbook.py (check YAML validity, required fields present, return detailed error messages)
- [ ] T029 [US4] Add handbook-missing safety check in src/brain/brain_loop.py (if handbook invalid or missing, log critical error, halt processing, update dashboard with warning)
- [ ] T030 [US4] Add default_classification fallback in src/brain/classifier.py (use handbook's default_classification for unlisted action types)

**Checkpoint**: User Story 4 complete — handbook governs all classifications

---

## Phase 7: User Story 5 — CEO Views Activity Logs (Priority: P2)

**Goal**: All actions logged to /Logs/YYYY-MM-DD.md with sufficient detail for audit

**Independent Test**: Run processing cycles. Open today's log. Verify all actions recorded with timestamps.

### Implementation for User Story 5

- [ ] T031 [US5] Create log entry formatter in src/logging/formatter.py (format different entry types: System Start, Email Check, Task Processed, Error per contracts/log-entry.md)
- [ ] T032 [US5] Enhance logger in src/logging/logger.py (add summary section at top of daily log, update summary on each append)
- [ ] T033 [US5] Add logging calls throughout codebase (email_watcher.py, brain_loop.py, dashboard updater — all operations logged)
- [ ] T034 [US5] Create error logging helper in src/logging/logger.py (log errors with type, context, severity, action taken)

**Checkpoint**: User Story 5 complete — full audit trail available

---

## Phase 8: User Story 6 — Manual Task Movement (Priority: P3)

**Goal**: System recognizes and respects manual file movements by user

**Independent Test**: Manually move task from /Needs_Action/ to /Done/. Run brain loop. Verify task not re-processed.

### Implementation for User Story 6

- [ ] T035 [US6] Create task file scanner in src/brain/scanner.py (scan all workflow folders, build map of task_id → current_location)
- [ ] T036 [US6] Add location-aware processing in src/brain/brain_loop.py (only process tasks in /Needs_Action/, skip tasks in other folders)
- [ ] T037 [US6] Add frontmatter status sync in src/brain/file_ops.py (when moving file, update status field in frontmatter to match destination folder)

**Checkpoint**: User Story 6 complete — manual user control respected

---

## Phase 9: Polish & Cross-Cutting Concerns

**Purpose**: Integration, entry points, and final validation

- [ ] T038 Create main.py entry point in src/main.py with CLI commands: init (create vault), auth (Gmail OAuth), run (brain loop + email check + dashboard update)
- [ ] T039 [P] Create CLI argument parser in src/main.py (--vault-path override, --dry-run mode, --verbose logging)
- [ ] T040 [P] Add single-instance lock in src/main.py (prevent concurrent runs via lock file)
- [ ] T041 Integration test: run full cycle with sample vault (init → auth simulation → create test task → run brain → verify /Done/ and logs)
- [ ] T042 Validate quickstart.md against actual implementation (verify all commands work, update if needed)
- [ ] T043 Final cleanup: remove debug prints, ensure all error paths logged, verify .gitignore complete

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately
- **Foundational (Phase 2)**: Depends on Setup completion — BLOCKS all user stories
- **User Stories (Phase 3-8)**: All depend on Foundational phase completion
  - User stories can proceed in priority order (P1 → P2 → P3)
  - Within P1: US1 → US2 → US3 (US2 needs logs from US1, US3 needs tasks from US1)
- **Polish (Phase 9)**: Depends on all user stories being complete

### User Story Dependencies

```
Phase 2 (Foundational)
         │
         ▼
    ┌────┴────┐
    │         │
   US1       (blocked)
    │
    ├────┬────┤
    │    │    │
   US2  US3  US4
    │    │    │
    └────┼────┘
         │
        US5
         │
        US6
         │
    Phase 9 (Polish)
```

- **US1 (Email Detection)**: Foundation only — independent
- **US2 (Dashboard)**: Needs logging from Foundation — can parallel with US1 after T010
- **US3 (Auto-Processing)**: Needs task files — depends on US1
- **US4 (Handbook Rules)**: Needs classifier — depends on US3
- **US5 (Activity Logs)**: Needs all operations logging — depends on US3
- **US6 (Manual Movement)**: Needs brain loop — depends on US3

### Parallel Opportunities

**Within Phase 1 (Setup)**:
```
T001 (pyproject.toml)
  │
  └─── T002, T003, T004, T005 [all parallel]
```

**Within Phase 2 (Foundational)**:
```
T006 (vault init)
  │
  └─── T007, T008, T010 [parallel]
         │
         └─── T009, T011 [parallel after T008]
```

**Within User Stories**:
- Tasks marked [P] within same story can run in parallel
- Most story tasks are sequential (each builds on previous)

---

## Implementation Strategy

### MVP First (User Stories 1-3 Only)

1. Complete Phase 1: Setup
2. Complete Phase 2: Foundational (CRITICAL)
3. Complete Phase 3: User Story 1 (Email Detection)
4. **STOP and VALIDATE**: Send test email, verify task file created
5. Complete Phase 4: User Story 2 (Dashboard)
6. **STOP and VALIDATE**: Check Dashboard.md shows counts
7. Complete Phase 5: User Story 3 (Auto-Processing)
8. **STOP and VALIDATE**: Test simple task moves to /Done/
9. MVP complete — system detects emails, shows status, processes simple tasks

### Full Bronze Delivery

1. Complete MVP (US1-US3)
2. Add US4 (Handbook Rules) — governance enforcement
3. Add US5 (Activity Logs) — audit trail
4. Add US6 (Manual Movement) — user control
5. Complete Polish phase — integration and validation
6. Bronze complete — ready for Silver features

---

## Summary

| Phase | Tasks | Purpose |
|-------|-------|---------|
| Setup | T001-T005 (5) | Project structure |
| Foundational | T006-T011 (6) | Core infrastructure |
| US1: Email Detection | T012-T017 (6) | Email → task files |
| US2: Dashboard | T018-T021 (4) | Status visibility |
| US3: Auto-Processing | T022-T026 (5) | Autonomous execution |
| US4: Handbook Rules | T027-T030 (4) | Governance |
| US5: Activity Logs | T031-T034 (4) | Audit trail |
| US6: Manual Movement | T035-T037 (3) | User control |
| Polish | T038-T043 (6) | Integration |

**Total Tasks**: 43

**MVP Scope**: Phases 1-5 (T001-T026) = 26 tasks

**Suggested First Milestone**: Complete through US1 (T001-T017 = 17 tasks) → working email detection
