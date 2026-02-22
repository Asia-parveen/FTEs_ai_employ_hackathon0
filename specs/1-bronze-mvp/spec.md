# Feature Specification: Bronze MVP — Digital FTE Foundation

**Feature Branch**: `1-bronze-mvp`
**Created**: 2026-01-20
**Status**: Draft
**Input**: Bronze level requirements from PROJECT_DECISIONS.md and approved constitution

## User Scenarios & Testing

### User Story 1 - CEO Receives Email Notification (Priority: P1)

The CEO (user) receives an important email. The system automatically detects it, creates a task file, and makes it visible in the Obsidian vault for the CEO to review.

**Why this priority**: This is the core input mechanism. Without email detection, no tasks enter the system.

**Independent Test**: Send a test email to the monitored inbox. Verify a new task file appears in `/Needs_Action/` within the polling interval.

**Acceptance Scenarios**:

1. **Given** the email watcher is running and monitoring the inbox, **When** a new email arrives, **Then** a markdown file is created in `/Needs_Action/` containing the email subject, sender, timestamp, and body summary.

2. **Given** an email has already been processed, **When** the watcher polls again, **Then** the same email is NOT processed twice (no duplicate files).

3. **Given** the Gmail connection fails, **When** the watcher attempts to poll, **Then** an error is logged to `/Logs/` and the system continues without crashing.

---

### User Story 2 - CEO Reviews Tasks on Dashboard (Priority: P1)

The CEO opens Obsidian and sees the Dashboard.md file showing the current status: how many tasks are pending, in progress, and completed.

**Why this priority**: The Dashboard is the CEO's primary interface for understanding system state.

**Independent Test**: Create sample task files in various folders. Open Dashboard.md and verify counts are accurate and recent activity is visible.

**Acceptance Scenarios**:

1. **Given** there are 3 files in `/Needs_Action/`, 1 in `/In_Progress/`, and 5 in `/Done/`, **When** the CEO opens Dashboard.md, **Then** the dashboard displays these counts accurately.

2. **Given** a new task was just created, **When** the CEO views the dashboard, **Then** the recent activity section shows this task with timestamp.

3. **Given** the vault folders exist but are empty, **When** the CEO opens the dashboard, **Then** all counts show zero and the system displays a "No pending tasks" message.

---

### User Story 3 - Claude Processes Simple Task Automatically (Priority: P1)

Claude (the AI brain) reads a task from `/Needs_Action/`, determines it's a simple informational task (no sensitive action needed), processes it, and moves it to `/Done/`.

**Why this priority**: This is the core autonomous behavior — the AI working without human intervention for safe tasks.

**Independent Test**: Create a task file with a simple informational request. Run the brain loop. Verify the file moves to `/Done/` with a completion note.

**Acceptance Scenarios**:

1. **Given** a task file exists in `/Needs_Action/` with a simple request (e.g., "summarize this email"), **When** Claude processes the task, **Then** the file is moved to `/Done/` with a summary added to the file content.

2. **Given** Claude is processing a task, **When** the task is completed, **Then** an entry is written to `/Logs/` with the action taken, timestamp, and outcome.

3. **Given** the Company_Handbook.md defines what is "simple" vs "sensitive", **When** Claude evaluates a task, **Then** it correctly classifies the task according to handbook rules.

---

### User Story 4 - Claude Follows Company Handbook Rules (Priority: P2)

Claude reads the Company_Handbook.md before processing any task to understand what actions it can take autonomously vs what requires human approval.

**Why this priority**: The handbook is the governance mechanism ensuring safe AI behavior.

**Independent Test**: Modify handbook rules. Process tasks. Verify Claude's behavior changes according to the new rules.

**Acceptance Scenarios**:

1. **Given** the handbook states "email replies require approval", **When** Claude processes a task that would require an email reply, **Then** Claude creates a plan file in `/Pending_Approval/` instead of auto-executing.

2. **Given** the handbook states "summarization is allowed", **When** Claude processes a summarization task, **Then** Claude executes immediately without creating a plan.

3. **Given** the handbook is missing or unreadable, **When** Claude attempts to process a task, **Then** Claude logs an error and does NOT process any tasks until the handbook is available.

---

### User Story 5 - CEO Views Activity Logs (Priority: P2)

The CEO can review what the AI has done by checking the `/Logs/` folder, which contains daily log files with all actions, decisions, and outcomes.

**Why this priority**: Audit trail is essential for trust and debugging.

**Independent Test**: Run several task processing cycles. Open the log file for today. Verify all actions are recorded with timestamps.

**Acceptance Scenarios**:

1. **Given** Claude processed 5 tasks today, **When** the CEO opens `/Logs/2026-01-20.md`, **Then** all 5 tasks are listed with timestamps, actions taken, and outcomes.

2. **Given** an error occurred during processing, **When** the CEO reviews logs, **Then** the error is recorded with details sufficient for debugging.

3. **Given** it's a new day, **When** the first task is processed, **Then** a new log file is created with today's date.

---

### User Story 6 - Manual Task Movement (Priority: P3)

The CEO manually moves files between folders to control the workflow (e.g., moving a task from `/Needs_Action/` to `/Done/` to dismiss it).

**Why this priority**: Manual override is a safety valve and user control mechanism.

**Independent Test**: Manually move a file from one folder to another in Obsidian. Verify the system recognizes the new state on next processing cycle.

**Acceptance Scenarios**:

1. **Given** a task is in `/Needs_Action/`, **When** the CEO moves it to `/Done/`, **Then** the next processing cycle does NOT attempt to process that task.

2. **Given** a task is in `/In_Progress/`, **When** the CEO moves it back to `/Needs_Action/`, **Then** Claude will re-process it on the next cycle.

---

### Edge Cases

- What happens when the vault folders don't exist? → System creates them on first run.
- What happens when Company_Handbook.md is missing? → System refuses to process tasks and logs error.
- What happens when two tasks have the same timestamp? → Unique filenames using timestamp + counter.
- What happens when email body is very long? → Truncate with "[truncated]" marker after reasonable limit.
- What happens when Gmail API rate limit is hit? → Log warning, wait, retry on next poll cycle.

## Requirements

### Functional Requirements

- **FR-001**: System MUST create an Obsidian vault with the following folder structure: `/Needs_Action/`, `/In_Progress/`, `/Pending_Approval/`, `/Approved/`, `/Done/`, `/Logs/`
- **FR-002**: System MUST include a `Dashboard.md` file at vault root displaying task counts per folder and recent activity
- **FR-003**: System MUST include a `Company_Handbook.md` file at vault root containing rules for autonomous vs approval-required actions
- **FR-004**: System MUST monitor a Gmail inbox for new emails at a configurable polling interval
- **FR-005**: System MUST create a markdown task file in `/Needs_Action/` for each new email detected, containing: sender, subject, timestamp, body (or summary)
- **FR-006**: System MUST NOT create duplicate task files for emails already processed
- **FR-007**: System MUST read Company_Handbook.md before processing any task to determine action classification
- **FR-008**: System MUST move completed simple tasks to `/Done/` with a completion note appended
- **FR-009**: System MUST log every action to `/Logs/YYYY-MM-DD.md` with timestamp, task reference, action taken, and outcome
- **FR-010**: System MUST recognize manual file movements by the user and respect the new file location
- **FR-011**: System MUST update Dashboard.md to reflect current task counts when the brain processes tasks
- **FR-012**: System MUST handle errors gracefully without crashing, logging all errors for later review

### Key Entities

- **Task File**: A markdown file representing work to be done. Contains source (email/whatsapp), timestamp, content, and status notes. Named with pattern: `{source}_{date}_{subject-slug}.md`
- **Dashboard**: Single markdown file showing system status. Contains folder counts, recent activity list, and system health indicators.
- **Company Handbook**: Single markdown file containing rules that govern Claude's autonomous behavior. Defines what is "simple" (auto-execute) vs "sensitive" (requires approval).
- **Log Entry**: Daily markdown file containing chronological record of all system actions. Each entry includes timestamp, task reference, action, outcome.

## Success Criteria

### Measurable Outcomes

- **SC-001**: New emails appear as task files in the vault within 10 minutes of arrival (assuming 5-minute polling)
- **SC-002**: 100% of processed tasks have corresponding log entries
- **SC-003**: Dashboard counts match actual file counts in folders with 100% accuracy
- **SC-004**: Zero duplicate task files for the same email
- **SC-005**: System runs for 24 hours without manual intervention or crashes
- **SC-006**: CEO can understand system state by viewing Dashboard.md alone (no need to check individual folders)
- **SC-007**: All handbook rules are correctly applied — no "simple" tasks require approval, no "sensitive" tasks are auto-executed
- **SC-008**: Error conditions are logged with sufficient detail for debugging (timestamp, error type, context)

## Assumptions

1. **Gmail Account**: User has a Gmail account with API access enabled (OAuth2 credentials configured outside the vault)
2. **Polling Interval**: Default polling interval is 5 minutes; this is acceptable for non-urgent email monitoring
3. **Single User**: This is a single-user system (one CEO, one Gmail account, one vault)
4. **Local Execution**: The system runs on the user's local machine, not a cloud server
5. **Obsidian Installed**: User has Obsidian installed and knows how to open a vault
6. **English Language**: Emails and tasks are in English
7. **Simple Task Definition**: For Bronze, "simple" means informational tasks only (summarize, categorize, acknowledge receipt). Any task requiring external action is NOT simple.
8. **No Attachments**: Email attachments are noted but not processed in Bronze
9. **Credentials Outside Vault**: Gmail credentials are stored in environment variables, never in the vault

## Out of Scope (Bronze)

The following are explicitly NOT included in Bronze MVP:

- WhatsApp monitoring (Silver)
- Plan.md generation for sensitive tasks (Silver)
- Approval workflow with `/Pending_Approval/` → `/Approved/` flow (Silver)
- MCP server for executing external actions (Silver)
- Cron scheduling (Silver)
- Any Gold features (accounting, social media, CEO briefings, etc.)

## Dependencies

- Gmail API access (external configuration required)
- Obsidian installed on user's machine
- File system access for vault operations
- Environment variables for credentials
