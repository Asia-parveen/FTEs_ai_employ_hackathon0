<!--
SYNC IMPACT REPORT
==================
Version change: 0.0.0 → 1.0.0
Bump rationale: MAJOR - Initial constitution creation for Digital FTE project

Added sections:
- Project Vision
- Hackathon Summary
- Scope Definitions (Bronze, Silver, Gold-Deferred)
- Architecture Overview (4 Layers)
- Core Workflow (Ralph Wiggum Loop)
- Folder Structure
- Key Constraints
- 5 Core Principles
- Governance

Templates status:
- .specify/templates/plan-template.md ⚠ pending (generic template, no updates needed)
- .specify/templates/spec-template.md ⚠ pending (generic template, no updates needed)
- .specify/templates/tasks-template.md ⚠ pending (generic template, no updates needed)

Follow-up TODOs: None
-->

# Digital FTE Constitution

## Project Vision

We are building a **Digital FTE (Full-Time Equivalent)** — an autonomous AI employee that works like a real human assistant, not a chatbot.

**Core Philosophy:**
- The AI works 24/7 without prompts
- It proactively detects work, plans, and executes
- It asks for human approval only when necessary
- It continues working until tasks are truly complete
- The user is treated as the CEO — the AI handles the operational work

**Use Case:** Personal / Freelancer AI Assistant that:
- Monitors emails and WhatsApp for important messages
- Identifies and prioritizes tasks
- Creates actionable plans
- Prepares drafts and responses
- Keeps the "CEO" informed without overwhelming them

## Hackathon Summary

**Event:** Personal AI Employee Hackathon 0 – Building Autonomous Digital FTEs (2026)

**Core Goal:** Build an AI that behaves like a real employee:
- Detects work automatically
- Creates plans
- Requests human approval for sensitive actions
- Executes only after approval
- Loops until completion (not just until a response is generated)

**Evaluation Levels:**

| Level | Description |
|-------|-------------|
| Bronze | Foundation — basic vault, one watcher, simple flow |
| Silver | Core Value — two watchers, approval workflow, MCP actions |
| Gold | Advanced — accounting, social media, CEO briefings (DEFERRED) |

**Target:** Bronze + Silver (Gold explicitly postponed)

## Scope Definitions

### Bronze Level (Foundation) — IN SCOPE

| Feature | Description |
|---------|-------------|
| Obsidian Vault | Local markdown files as the entire GUI |
| Dashboard.md | Status overview, active tasks, recent activity |
| Company_Handbook.md | Rules, approval policies, behavior guidelines |
| One Watcher | Email (Gmail) monitoring via Python script |
| Basic Workflow | Needs_Action → In_Progress → Done |
| Claude Integration | Reads/writes markdown, makes decisions |
| Logging | Audit trail of all actions in /Logs |
| Manual Interaction | File movement = user commands |

### Silver Level (Core Value) — IN SCOPE

| Feature | Description |
|---------|-------------|
| Second Watcher | WhatsApp monitoring added |
| Plan.md Auto-Generation | Claude creates plans for non-trivial tasks |
| Approval Workflow | Pending_Approval → Approved → Done |
| One MCP Server | Email actions (draft, send) |
| Cron Scheduling | Periodic execution (every ~5 minutes) |
| HITL Safety | Sensitive actions blocked until human approves |

### Gold Level — DEFERRED (OUT OF SCOPE)

**Explicitly NOT being designed or built:**
- Accounting/finance integration
- Social media automation
- Weekly CEO briefing generation
- Multi-agent orchestration
- Advanced error recovery workflows
- Payment drafting
- Calendar integration
- Voice/call handling

## Architecture Overview

The system has 4 distinct layers:

### Layer 1: Brain (Reasoning Engine)
- **Technology:** Claude Code (CLI-based)
- **Responsibilities:**
  - Reading task files from the vault
  - Thinking and planning
  - Writing plans and reports
  - Deciding what requires approval vs auto-execute
  - Following rules from Company_Handbook.md

### Layer 2: Memory + GUI (State & Interface)
- **Technology:** Obsidian (local markdown vault)
- **This IS the GUI** — no web frontend exists
- **Contents:**
  - Dashboard.md (status board)
  - Company_Handbook.md (rules engine)
  - Task folders (Needs_Action, Pending_Approval, etc.)
  - Logs (audit trail)

### Layer 3: Senses (Watchers)
- **Technology:** Python background scripts
- **Purpose:** Detect external events
- **Sources:** Gmail, WhatsApp, file system changes
- **Behavior:** On detection → create markdown file in /Needs_Action

### Layer 4: Hands (Actions)
- **Technology:** MCP Servers (Node.js or Python)
- **Purpose:** Execute actions in the external world
- **Examples:** Send emails, create drafts, browser automation
- **Safety Rule:** Sensitive actions ALWAYS require prior approval

## Core Workflow

### The Ralph Wiggum Loop

The AI MUST keep iterating until a task is truly complete. Completion is defined by files reaching `/Done/`, not by generating a response.

### Standard Flow

```
[External Event Occurs]
         ↓
    Watcher detects it
         ↓
    Creates file in /Needs_Action
         ↓
    Claude reads file + Company_Handbook
         ↓
    Claude decides action type
         ↓
   ┌─────┴─────┐
   │           │
[Simple]    [Sensitive]
   │           │
   ↓           ↓
Execute    Write Plan.md
   │           │
   ↓           ↓
/Done     /Pending_Approval
               │
               ↓
        Human reviews
               │
        ┌──────┴──────┐
        │             │
    [Approve]     [Reject]
        │             │
        ↓             ↓
    /Approved     /Done (with rejection note)
        │
        ↓
    Claude executes via MCP
        │
        ↓
      /Done
```

### File Movement = User Interaction

| User Action | System Meaning |
|-------------|----------------|
| Move file to /Approved | "Yes, proceed with this plan" |
| Move file to /Done with note | "No, reject this" |
| Edit Plan.md before approving | "Modify the approach" |
| Leave in /Pending_Approval | "Not yet, I'll review later" |

## Folder Structure

```
/Vault
├── Dashboard.md              # Live status board
├── Company_Handbook.md       # Rules and policies
│
├── Needs_Action/             # Inbox — watchers drop tasks here
│   ├── email_2026-01-20_client-question.md
│   └── whatsapp_2026-01-20_meeting-request.md
│
├── In_Progress/              # Claude is actively working on these
│
├── Pending_Approval/         # Plans waiting for human "yes"
│   └── plan_reply-to-client.md
│
├── Approved/                 # Human approved, ready to execute
│
├── Done/                     # Completed work (archive)
│   └── email_2026-01-19_invoice-received.md
│
└── Logs/                     # Audit trail
    └── 2026-01-20.md
```

### File Responsibilities

| File/Folder | Purpose |
|-------------|---------|
| `Dashboard.md` | Real-time status — task counts, recent activity, alerts |
| `Company_Handbook.md` | Rules engine — defines what Claude can/cannot do autonomously |
| `Needs_Action/` | Inbox — unprocessed tasks from watchers |
| `In_Progress/` | Tasks Claude is currently working on |
| `Pending_Approval/` | Plans requiring human approval before execution |
| `Approved/` | Human has approved — Claude may execute |
| `Done/` | Completed tasks — archive and reference |
| `Logs/` | Audit trail — every decision, action, and outcome recorded |

## Key Constraints

### This Project Is NOT:

| Explicitly NOT | Reason |
|----------------|--------|
| A chatbot | AI works proactively, not reactively |
| A web application | No Next.js, React, or browser UI |
| A frontend project | Obsidian markdown IS the interface |
| Daemon-based | Uses cron-style polling, not long-running processes |
| A single-response system | MUST loop until tasks reach /Done |

### This Project IS:

- CLI-based (Claude Code)
- File-driven (markdown = state)
- Autonomous (works without prompts)
- Human-in-the-loop for safety
- Incremental (Bronze → Silver → Gold)

## Core Principles

### I. Simplicity First

Every feature MUST start with the simplest working implementation.

- Add complexity only when Bronze is stable
- Prefer clarity over cleverness
- No premature optimization
- No speculative features

**Rationale:** Complexity breeds bugs. A working simple system beats a broken sophisticated one.

### II. Incremental Build

Bronze MUST fully work before Silver features activate.

- Silver EXTENDS Bronze, does not replace it
- Each layer builds on proven foundations
- No skipping levels
- Validate each level before proceeding

**Rationale:** Stable foundations prevent cascading failures.

### III. Human-in-the-Loop (HITL) Safety

Sensitive actions MUST require explicit human approval.

- Approval = moving file to /Approved folder
- No credentials stored in vault
- Support dry-run mode for testing
- Maintain audit logs for all actions
- Never auto-execute financial, external communication, or destructive actions

**Rationale:** Autonomous systems require human oversight for trust and safety.

### IV. File-Based State

Markdown files ARE the state. No hidden databases.

- File movement IS user interaction
- All state MUST be visible in the vault
- No external state stores for core workflow
- Human-readable format always

**Rationale:** Transparency enables debugging, auditing, and user trust.

### V. Completion-Driven (Ralph Wiggum Loop)

The AI MUST keep working until tasks reach /Done.

- A response is NOT completion
- Completion = measurable outcome (file in /Done)
- Loop until truly finished
- No partial completions marked as done

**Rationale:** Real employees finish work; they don't just respond.

## Governance

### Amendment Procedure
1. Propose change with rationale
2. Document impact on existing workflow
3. Update this constitution
4. Update dependent templates if affected
5. Log change in Document History

### Versioning Policy
- **MAJOR:** Backward incompatible changes to principles or workflow
- **MINOR:** New principles or sections added
- **PATCH:** Clarifications, typos, non-breaking refinements

### Compliance Review
- All development MUST verify alignment with these principles
- PRs affecting core workflow require constitution compliance check
- Violations require documented justification or constitution amendment

### Major Decisions Log

| Decision | Rationale | Date |
|----------|-----------|------|
| Obsidian as GUI | No web frontend needed; markdown is readable, editable, version-controllable | 2026-01-20 |
| Bronze + Silver together | Foundation and core value should be built as one coherent system | 2026-01-20 |
| Gold deferred | Avoid over-engineering; stability first | 2026-01-20 |
| Cron over daemon | Simpler, more predictable, easier to debug | 2026-01-20 |
| Email as first watcher | Most universal, well-documented API (Gmail) | 2026-01-20 |
| File movement = approval | No need for separate approval UI; Obsidian is the interface | 2026-01-20 |
| One MCP server for Silver | Start with email actions; expand later if needed | 2026-01-20 |
| Environment variables for secrets | Security best practice; no credentials in vault | 2026-01-20 |

### Open Questions

| Question | Options | Status |
|----------|---------|--------|
| Email scope | Capture all emails vs filter by label/sender? | Pending decision |
| WhatsApp approach | whatsapp-web.js (unofficial) vs Business API (official)? | Pending decision |
| Cron frequency | 5 minutes proposed — acceptable? | Pending confirmation |
| MCP setup | Already configured or needs setup? | Pending confirmation |

**Version**: 1.0.0 | **Ratified**: 2026-01-20 | **Last Amended**: 2026-01-20
