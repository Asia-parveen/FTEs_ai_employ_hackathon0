# Feature Specification: Silver Tier Core — Human-in-the-Loop Approval System

**Feature Branch**: `002-silver-core`
**Created**: 2026-01-25
**Status**: Draft
**Input**: Silver Tier Core extends Bronze MVP with Human-in-the-Loop approval workflow, WhatsApp monitoring, and MCP server for email actions

## User Scenarios & Testing

### User Story 1 - AI Halts on Sensitive Email and Requests Approval (Priority: P1)

Claude (the AI brain) reads a task requiring external action (like email reply), detects it as sensitive, generates a detailed Plan.md document, and moves the task to `/Pending_Approval/` for human review instead of auto-executing.

**Why this priority**: Core safety mechanism - without HITL approval workflow, sensitive actions could be executed without human oversight.

**Independent Test**: Create a task file with a request that requires email reply. Run the brain loop. Verify task moves to `/Pending_Approval/` with Plan.md attached, NOT executed.

**Acceptance Scenarios**:

1. **Given** a task in `/Needs_Action/` requests "reply to client X with pricing info", **When** Claude processes the task, **Then** Claude creates a Plan.md document, moves task to `/Pending_Approval/`, and logs "Task requires approval".

2. **Given** a task is already in `/Pending_Approval/`, **When** Claude processes tasks again, **Then** Claude skips this task and continues with other tasks.

3. **Given** the Company_Handbook.md defines "email replies require approval", **When** Claude processes an email reply task, **Then** Claude follows the handbook rule without exception.

---

### User Story 2 - CEO Reviews and Approves Sensitive Task (Priority: P1)

The CEO opens Obsidian, sees tasks in `/Pending_Approval/`, reviews the Plan.md document, and moves the task to `/Approved/` to authorize execution.

**Why this priority**: Human oversight is essential - the CEO must understand what will happen before authorizing external actions.

**Independent Test**: Create a task in `/Pending_Approval/` with Plan.md. Manually move to `/Approved/`. Verify Claude executes the plan on next cycle.

**Acceptance Scenarios**:

1. **Given** a task with Plan.md is in `/Pending_Approval/`, **When** the CEO moves it to `/Approved/`, **Then** Claude executes the plan on next processing cycle.

2. **Given** a task is moved to `/Approved/` without Plan.md, **When** Claude processes it, **Then** Claude logs an error and moves task back to `/Pending_Approval/` with "Missing plan" note.

3. **Given** the CEO rejects a task by moving it to `/Done/` from `/Pending_Approval/`, **When** Claude processes tasks, **Then** Claude logs "Task rejected" and does not execute.

---

### User Story 3 - Claude Executes Approved Tasks via MCP Server (Priority: P2)

Claude reads approved tasks from `/Approved/`, uses the MCP server to execute external actions (like sending emails), and moves completed tasks to `/Done/`.

**Why this priority**: MCP execution enables real external action - this is the "hands" layer that makes the AI useful beyond information processing.

**Independent Test**: Create approved task with email send plan. Run brain loop. Verify email is sent via MCP server and task moves to `/Done/`.

**Acceptance Scenarios**:

1. **Given** a task in `/Approved/` with "send email to client" plan, **When** Claude processes the task, **Then** Claude uses MCP server to send the email and moves task to `/Done/`.

2. **Given** the MCP server fails during execution, **When** Claude attempts the task, **Then** Claude logs error, leaves task in `/Approved/` with "retry needed" note.

3. **Given** a task execution is successful, **When** Claude completes it, **Then** Claude updates the task file with execution timestamp and outcome summary.

---

### User Story 4 - WhatsApp Messages Create Tasks (Priority: P2)

WhatsApp watcher monitors WhatsApp for new messages, creates task files in `/Needs_Action/` similar to email watcher, with source marked as "whatsapp".

**Why this priority**: Second input channel expands system utility - WhatsApp is critical for team communication.

**Independent Test**: Send test WhatsApp message. Verify task file appears in `/Needs_Action/` within polling interval with "whatsapp" source.

**Acceptance Scenarios**:

1. **Given** WhatsApp watcher is running, **When** a new WhatsApp message arrives, **Then** a task file is created in `/Needs_Action/` with source "whatsapp".

2. **Given** WhatsApp and email both create tasks, **When** Claude processes tasks, **Then** Claude treats both sources equally according to content sensitivity.

3. **Given** WhatsApp connection fails, **When** watcher attempts to poll, **Then** error is logged and system continues without crashing.

---

### User Story 5 - Dashboard Shows Approval Workflow Status (Priority: P3)

Dashboard.md displays counts for `/Pending_Approval/` and `/Approved/` folders, giving CEO complete visibility into approval workflow state.

**Why this priority**: Transparency in approval process - CEO needs to see what's waiting for review and what's approved but not yet executed.

**Independent Test**: Create tasks in `/Pending_Approval/` and `/Approved/`. Open Dashboard.md. Verify counts are accurate.

**Acceptance Scenarios**:

1. **Given** there are 3 tasks in `/Pending_Approval/` and 2 in `/Approved/`, **When** CEO opens Dashboard.md, **Then** dashboard displays these counts accurately.

2. **Given** a task moves from `/Pending_Approval/` to `/Approved/`, **When** dashboard updates, **Then** counts reflect the change within 5 minutes.

3. **Given** no tasks in approval folders, **When** CEO views dashboard, **Then** approval sections show zero counts with "No pending approvals" message.

### Edge Cases

- What happens when Company_Handbook.md has conflicting rules? → System uses "most restrictive" rule (block over execute).
- What happens when WhatsApp message contains sensitive content but watcher can't detect it? → Claude detects during processing and moves to `/Pending_Approval/`.
- What happens when CEO approves task but Plan.md is incomplete? → Claude logs error, moves back to `/Pending_Approval/` with "Plan incomplete" note.
- What happens when MCP server is unavailable during execution? → Claude logs error, leaves task in `/Approved/` for retry, continues with other tasks.
- What happens when same task appears from both email and WhatsApp? → System creates two separate task files; Claude processes independently.
- What happens when approval workflow folders don't exist? → System creates them on first run (consistent with Bronze behavior).

## Requirements

### Functional Requirements

- **FR-001**: System MUST detect sensitive tasks requiring human approval based on Company_Handbook.md rules
- **FR-002**: System MUST generate a Plan.md document for all tasks requiring approval, containing action steps, risks, and expected outcomes
- **FR-003**: System MUST move sensitive tasks to `/Pending_Approval/` folder instead of auto-executing
- **FR-004**: System MUST NOT execute any task in `/Pending_Approval/` without explicit human approval
- **FR-005**: System MUST only execute tasks from `/Approved/` folder when Plan.md is present and complete
- **FR-006**: System MUST use MCP server for executing external actions (email sending)
- **FR-007**: System MUST monitor WhatsApp for new messages and create task files in `/Needs_Action/` with source "whatsapp"
- **FR-008**: System MUST treat WhatsApp tasks with same sensitivity rules as email tasks
- **FR-009**: Dashboard.md MUST display counts for `/Pending_Approval/` and `/Approved/` folders
- **FR-010**: System MUST log all approval workflow state changes with timestamps
- **FR-011**: System MUST handle MCP server failures gracefully without crashing
- **FR-012**: System MUST create `/Pending_Approval/` and `/Approved/` folders if they don't exist
- **FR-013**: System MUST validate Plan.md completeness before executing approved tasks
- **FR-014**: System MUST provide clear error messages when approval workflow fails
- **FR-015**: System MUST respect manual file movements by user (CEO) as approval/rejection signals

### Key Entities

- **Plan.md Document**: Structured document generated by Claude containing proposed action steps, risks, and expected outcomes for sensitive tasks. Must be human-readable and reviewable before approval.
- **Approval Workflow State**: The lifecycle of a task through folders: `/Needs_Action/` → `/Pending_Approval/` → `/Approved/` → `/Done/`
- **Sensitive Task Definition**: Any task requiring external action (email reply, data modification, external API call) as defined in Company_Handbook.md
- **WhatsApp Task**: Task created from WhatsApp message, identical format to email tasks but with source "whatsapp"
- **MCP Server Interface**: Boundary layer for executing external actions, abstracting implementation details from Claude

## Success Criteria

### Measurable Outcomes

- **SC-001**: 100% of sensitive tasks requiring external action are blocked from auto-execution and moved to `/Pending_Approval/`
- **SC-002**: CEO can review and approve/reject tasks in under 30 seconds per task by reading Plan.md and moving files
- **SC-003**: WhatsApp messages appear as tasks in `/Needs_Action/` within 10 minutes of arrival (same as email)
- **SC-004**: Approved tasks with complete Plan.md are executed via MCP server with 95% success rate on first attempt
- **SC-005**: Dashboard displays accurate folder counts for `/Pending_Approval/` and `/Approved/` within 5 minutes of state changes
- **SC-006**: System runs for 72 hours without manual intervention when handling mixed simple/sensitive tasks
- **SC-007**: Zero sensitive tasks bypass approval workflow due to system error
- **SC-008**: All approval workflow state transitions are logged with timestamps and reason codes
- **SC-009**: CEO understands system state by viewing Dashboard.md alone (no need to check individual approval folders)
- **SC-010**: WhatsApp task processing matches email task processing in accuracy and speed (±10% variance)

