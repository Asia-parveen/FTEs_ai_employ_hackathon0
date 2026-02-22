# Implementation Tasks: Silver Tier Core — Human-in-the-Loop Approval System

**Feature**: Silver Tier Core — Human-in-the-Loop Approval System
**Branch**: `002-silver-core`
**Generated**: 2026-01-25
**Spec**: [spec.md](./spec.md)
**Plan**: [plan.md](./plan.md)

## Overview

Silver tier extends Bronze MVP with Human-in-the-Loop approval workflow. Extends existing Bronze foundation with minimal additions: WhatsApp dummy watcher (simulated), Plan.md generation, approval workflow folders, MCP server integration, and dashboard extensions.

## Dependencies

### User Story Completion Order
1. **US1** (P1): Sensitive task detection and Plan.md generation → blocking for US2, US3
2. **US2** (P1): Approval workflow handling → depends on US1
3. **US3** (P2): MCP execution → depends on US1, US2
4. **US4** (P2): WhatsApp dummy watcher → can run in parallel with US1-3
5. **US5** (P3): Dashboard extensions → depends on US1 folder structure

### Parallel Execution Opportunities
- **Setup phase** tasks can run in parallel with Bronze verification
- **US4 (WhatsApp dummy)** can develop in parallel with US1-3 (simulated only)
- **Unit tests** can be written in parallel with implementation
- **Bronze verification** runs independently before Silver development

## Phase 1: Setup & Bronze Verification

### Goal
Verify Bronze stability and prepare Silver extension environment.

### Independent Test Criteria
All Bronze acceptance tests pass; email watcher creates tasks; simple tasks auto-execute; dashboard shows accurate Bronze counts.

### Tasks

- [ ] T001 Verify Bronze MVP functionality by running all existing tests
- [ ] T002 Create Silver module directories: `src/mcp/` and update `src/brain/`, `src/watchers/`, `src/vault/`, `src/dashboard/`
- [ ] T003 Update `pyproject.toml` with new dependencies: add mcp-client library reference
- [ ] T004 Create environment variables template `.env.silver` with `WHATSAPP_DUMMY_ENABLED=true`, `MCP_SERVER_URL`
- [ ] T005 Update `.gitignore` with Silver-specific files: `.processed_whatsapp.json`, `*_plan.md`
- [ ] T006 Create test fixtures directory `tests/fixtures/sample_whatsapp/` with dummy message files

## Phase 2: Foundational (Blocking Prerequisites)

### Goal
Create core approval workflow infrastructure blocking all user stories.

### Independent Test Criteria
Approval folders exist; Plan.md template available; basic folder detection works.

### Tasks

- [ ] T007 Extend `src/vault/init_vault.py` to create `/Pending_Approval/` and `/Approved/` folders on first run
- [ ] T008 Create `src/vault/templates/Plan.md` template with sections: Action Steps, Risks, Expected Outcomes
- [ ] T009 Update `src/brain/classifier.py` base class with sensitivity detection stub method `is_sensitive_task()`
- [ ] T010 Create `src/mcp/mcp_interface.py` abstract boundary layer for MCP server communication
- [ ] T011 Update `src/logging/logger.py` to include approval workflow log categories
- [ ] T012 Create `tests/unit/test_vault_init_extended.py` verifying new folder creation

## Phase 3: User Story 1 - Sensitive Task Detection & Plan.md Generation (P1)

### Goal
AI detects sensitive tasks, generates Plan.md documents, moves tasks to `/Pending_Approval/`.

### Independent Test Criteria
Sensitive email task → creates Plan.md → moves to `/Pending_Approval/` → not auto-executed.

### Tasks

- [ ] T013 [US1] Extend `src/brain/classifier.py` with `is_sensitive_task()` method reading Company_Handbook.md rules
- [ ] T014 [US1] Create `src/brain/planner.py` with `generate_plan()` method creating structured Plan.md documents
- [ ] T015 [US1] Update `src/brain/processor.py` main loop to detect sensitive tasks and call planner
- [ ] T016 [US1] Implement file movement logic in `src/brain/processor.py` to move sensitive tasks to `/Pending_Approval/`
- [ ] T017 [US1] Create `tests/unit/test_classifier_extended.py` with sensitive task detection test cases
- [ ] T018 [US1] Create `tests/unit/test_planner.py` verifying Plan.md generation format and content
- [ ] T019 [US1] Update `src/logging/logger.py` to log "Task requires approval" with task ID and reason
- [ ] T020 [US1] Create `tests/integration/test_sensitive_task_flow.py` testing full US1 acceptance scenarios

## Phase 4: User Story 2 - CEO Approval Workflow (P1)

### Goal
CEO reviews Plan.md, moves files to approve/reject; system respects manual file movements.

### Independent Test Criteria
Task in `/Pending_Approval/` with Plan.md → CEO moves to `/Approved/` → system executes on next cycle.

### Tasks

- [ ] T021 [US2] Update `src/brain/processor.py` to skip tasks in `/Pending_Approval/` folder (no auto-execution)
- [ ] T022 [US2] Implement `/Approved/` folder monitoring in `src/brain/processor.py` main loop
- [ ] T023 [US2] Add Plan.md validation in `src/brain/processor.py` checking for complete plans before execution
- [ ] T024 [US2] Implement error handling for tasks moved to `/Approved/` without Plan.md (move back with note)
- [ ] T025 [US2] Add rejection detection: tasks moved from `/Pending_Approval/` to `/Done/` → log "Task rejected"
- [ ] T026 [US2] Create `tests/unit/test_approval_workflow.py` testing file movement semantics
- [ ] T027 [US2] Update `src/logging/logger.py` with approval state transition logging
- [ ] T028 [US2] Create `tests/integration/test_ceo_approval_flow.py` testing US2 acceptance scenarios

## Phase 5: User Story 3 - MCP Server Execution (P2)

### Goal
Claude executes approved tasks via MCP server for email actions.

### Independent Test Criteria
Task in `/Approved/` with Plan.md → MCP server executes email → task moves to `/Done/`.

### Tasks

- [ ] T029 [US3] Create `src/mcp/email_client.py` implementing email actions via Claude Code MCP server
- [ ] T030 [US3] Implement MCP failure handling in `src/mcp/email_client.py` with retry logic and error logging
- [ ] T031 [US3] Update `src/brain/processor.py` to call MCP client for approved tasks execution
- [ ] T032 [US3] Add task file update logic in `src/brain/processor.py` to append execution timestamp and outcome
- [ ] T033 [US3] Create `tests/unit/test_mcp_client.py` with mocked MCP server responses
- [ ] T034 [US3] Implement graceful degradation: MCP unavailable → leave task in `/Approved/` with "retry needed"
- [ ] T035 [US3] Update `src/logging/logger.py` with MCP execution outcomes (success/failure)
- [ ] T036 [US3] Create `tests/integration/test_mcp_execution.py` testing US3 acceptance scenarios

## Phase 6: User Story 4 - WhatsApp Dummy Watcher (P2)

### Goal
Simulated WhatsApp monitoring creates test task files for workflow validation.

### Independent Test Criteria
Dummy watcher creates `whatsapp_*` task files in `/Needs_Action/` when enabled.

### Tasks

- [ ] T037 [US4] Create `src/watchers/whatsapp_dummy_watcher.py` generating simulated WhatsApp message files
- [ ] T038 [US4] Implement environment variable control: `WHATSAPP_DUMMY_ENABLED=true/false`
- [ ] T039 [US4] Add deduplication tracking in `.processed_whatsapp.json` (consistent with email approach)
- [ ] T040 [US4] Update `src/watchers/__init__.py` to conditionally import dummy watcher based on env var
- [ ] T041 [US4] Create `tests/unit/test_whatsapp_dummy_watcher.py` verifying file creation and format
- [ ] T042 [US4] Ensure `src/brain/classifier.py` treats `whatsapp_` tasks with same sensitivity rules as `email_`
- [ ] T043 [US4] Update `src/logging/logger.py` with dummy watcher activity logging
- [ ] T044 [US4] Create `tests/integration/test_whatsapp_dummy_flow.py` testing US4 acceptance scenarios

## Phase 7: User Story 5 - Dashboard Approval Status (P3)

### Goal
Dashboard.md displays `/Pending_Approval/` and `/Approved/` folder counts.

### Independent Test Criteria
Dashboard shows accurate approval folder counts within 5 minutes of state changes.

### Tasks

- [ ] T045 [US5] Extend `src/dashboard/updater.py` to count files in `/Pending_Approval/` and `/Approved/` folders
- [ ] T046 [US5] Update `src/vault/templates/Dashboard.md` template with approval workflow status section
- [ ] T047 [US5] Implement "No pending approvals" message when approval folders are empty
- [ ] T048 [US5] Ensure dashboard updates within 5 minutes (same polling as Bronze)
- [ ] T049 [US5] Create `tests/unit/test_dashboard_extended.py` verifying approval count accuracy
- [ ] T050 [US5] Update `tests/integration/test_brain_loop_extended.py` to verify dashboard updates during approval flow
- [ ] T051 [US5] Test dashboard visibility: CEO understands state without checking individual folders

## Phase 8: Polish & Cross-Cutting Concerns

### Goal
Complete approval workflow with error handling, logging, and integration polish.

### Independent Test Criteria
System runs 72 hours without manual intervention; zero sensitive tasks bypass approval; all state transitions logged.

### Tasks

- [ ] T052 Implement orphaned file recovery in `src/brain/processor.py` detecting files in wrong states
- [ ] T053 Add comprehensive error messages for approval workflow failures in `src/brain/processor.py`
- [ ] T054 Create manual recovery documentation in `quickstart.md` for persistent failures
- [ ] T055 Implement Bronze regression test suite verifying no Bronze behavior changes
- [ ] T056 Create end-to-end test `tests/integration/test_silver_full_workflow.py` with mixed simple/sensitive tasks
- [ ] T057 Update `src/logging/logger.py` with "RECOVERY:" prefix for system recovery actions
- [ ] T058 Add environment variable toggle for Silver features: `SILVER_FEATURES_ENABLED=true/false`
- [ ] T059 Create final verification checklist in `checklists/silver-verification.md`
- [ ] T060 Update `quickstart.md` with Silver setup, approval demo, and Bronze regression steps

## Implementation Strategy

### MVP First Approach
1. **Minimum Viable Product**: US1 + US2 (sensitive task detection + CEO approval)
2. **Core Value Add**: Add US3 (MCP execution) for real external actions
3. **Extended Testing**: Add US4 (WhatsApp dummy) for additional workflow validation
4. **Visibility**: Add US5 (Dashboard) for complete approval transparency

### Incremental Delivery
- **Week 1**: Setup + US1 foundation (blocking)
- **Week 2**: US2 approval workflow + US3 MCP integration
- **Week 3**: US4 dummy watcher + US5 dashboard + polish
- **Week 4**: Integration testing, Bronze regression, documentation

### Parallel Development Streams
1. **Stream A**: Approval workflow (US1, US2, US5) - core safety
2. **Stream B**: MCP execution (US3) - external actions
3. **Stream C**: WhatsApp dummy (US4) - additional testing
4. **Stream D**: Testing & polish - quality assurance

## Verification Criteria

### Each User Story Complete When:
- **US1**: Sensitive tasks correctly detected → Plan.md generated → moved to `/Pending_Approval/`
- **US2**: CEO file movements correctly interpreted → approved tasks executed → rejected tasks logged
- **US3**: MCP server executes email actions → successful tasks to `/Done/` → failures handled gracefully
- **US4**: Dummy watcher creates test files → processed correctly → no real WhatsApp dependencies
- **US5**: Dashboard shows accurate approval counts → updates within 5 minutes → clear status visibility

### System Complete When:
- All 60 tasks completed and verified
- Bronze regression tests pass (no behavior changes)
- 72-hour stability test passes with mixed task types
- Zero sensitive tasks bypass approval workflow
- All acceptance scenarios from spec pass

## Task Summary

- **Total Tasks**: 60
- **Setup Phase**: 6 tasks (10%)
- **Foundational Phase**: 6 tasks (10%)
- **US1 Phase**: 8 tasks (13%)
- **US2 Phase**: 8 tasks (13%)
- **US3 Phase**: 8 tasks (13%)
- **US4 Phase**: 8 tasks (13%)
- **US5 Phase**: 7 tasks (12%)
- **Polish Phase**: 9 tasks (15%)

- **Parallelizable Tasks**: ~40% (marked with [P] or independent modules)
- **Blocking Dependencies**: US1 → US2 → US3 sequential; US4, US5 can run in parallel
- **Estimated Complexity**: Medium - extends Bronze foundation with focused additions