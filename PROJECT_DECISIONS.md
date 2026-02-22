# PROJECT_DECISIONS.md
## Long-Term Memory for Digital FTE Hackathon Project

**Last Updated:** 2026-01-20
**Status:** Active Development (Bronze + Silver)

---

# Project Vision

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

---

# Hackathon Summary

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

**Our Target:** Bronze + Silver (Gold explicitly postponed)

---

# Scope Definition

## Bronze Level (Foundation)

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

## Silver Level (Core Value)

| Feature | Description |
|---------|-------------|
| Second Watcher | WhatsApp monitoring added |
| Plan.md Auto-Generation | Claude creates plans for non-trivial tasks |
| Approval Workflow | Pending_Approval → Approved → Done |
| One MCP Server | Email actions (draft, send) |
| Cron Scheduling | Periodic execution (every ~5 minutes) |
| HITL Safety | Sensitive actions blocked until human approves |

## Gold Level (Deferred)

**Explicitly OUT OF SCOPE for current development.**

Will only be considered after Bronze + Silver are stable and complete.

Gold features NOT being designed or built:
- Accounting/finance integration
- Social media automation
- Weekly CEO briefing generation
- Multi-agent orchestration
- Advanced error recovery workflows
- Payment drafting
- Calendar integration
- Voice/call handling

---

# Architecture Overview

The system has 4 distinct layers:

## 1. Brain (Reasoning Engine)
- **Technology:** Claude Code (CLI-based)
- **Responsibilities:**
  - Reading task files from the vault
  - Thinking and planning
  - Writing plans and reports
  - Deciding what requires approval vs auto-execute
  - Following rules from Company_Handbook.md

## 2. Memory + GUI (State & Interface)
- **Technology:** Obsidian (local markdown vault)
- **This IS the GUI** — no web frontend exists
- **Contents:**
  - Dashboard.md (status board)
  - Company_Handbook.md (rules engine)
  - Task folders (Needs_Action, Pending_Approval, etc.)
  - Logs (audit trail)

## 3. Senses (Watchers)
- **Technology:** Python background scripts
- **Purpose:** Detect external events
- **Sources:** Gmail, WhatsApp, file system changes
- **Behavior:** On detection → create markdown file in /Needs_Action

## 4. Hands (Actions)
- **Technology:** MCP Servers (Node.js or Python)
- **Purpose:** Execute actions in the external world
- **Examples:** Send emails, create drafts, browser automation
- **Safety Rule:** Sensitive actions ALWAYS require prior approval

---

# Core Workflow

## The Ralph Wiggum Loop

The AI must keep iterating until a task is truly complete. Completion is defined by files reaching `/Done/`, not by generating a response.

## Standard Flow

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

## File Movement = User Interaction

| User Action | System Meaning |
|-------------|----------------|
| Move file to /Approved | "Yes, proceed with this plan" |
| Move file to /Done with note | "No, reject this" |
| Edit Plan.md before approving | "Modify the approach" |
| Leave in /Pending_Approval | "Not yet, I'll review later" |

---

# Folder Structure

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

## File Responsibilities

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

---

# Key Constraints

## This Project Is NOT:

| Explicitly NOT | Reason |
|----------------|--------|
| A chatbot | AI works proactively, not reactively |
| A web application | No Next.js, React, or browser UI |
| A frontend project | Obsidian markdown IS the interface |
| Daemon-based | Uses cron-style polling, not long-running processes |
| A single-response system | Must loop until tasks reach /Done |

## This Project IS:

- CLI-based (Claude Code)
- File-driven (markdown = state)
- Autonomous (works without prompts)
- Human-in-the-loop for safety
- Incremental (Bronze → Silver → Gold)

---

# Design Principles

## 1. Simplicity First
- Start with the simplest working system
- Add complexity only when Bronze is stable
- Prefer clarity over cleverness

## 2. Incremental Build
- Bronze must fully work before Silver features activate
- Silver EXTENDS Bronze, does not replace it
- Each layer builds on proven foundations

## 3. Human-in-the-Loop (HITL) Safety
- Sensitive actions require explicit human approval
- Approval = moving file to /Approved folder
- No credentials stored in vault
- Support dry-run mode for testing
- Maintain audit logs for accountability

## 4. File-Based State
- Markdown files ARE the state
- File movement IS user interaction
- No hidden database or external state

## 5. Completion-Driven (Ralph Wiggum Loop)
- AI keeps working until tasks reach /Done
- A response is not completion
- Completion = measurable outcome

---

# Major Decisions Log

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

---

# Open Questions

These items need resolution before or during implementation:

| Question | Options | Status |
|----------|---------|--------|
| Email scope | Capture all emails vs filter by label/sender? | Pending decision |
| WhatsApp approach | whatsapp-web.js (unofficial) vs Business API (official)? | Pending decision |
| Cron frequency | 5 minutes proposed — acceptable? | Pending confirmation |
| MCP setup | Already configured or needs setup? | Pending confirmation |

---

# Next Steps

## Immediate (Bronze)

1. **Create Obsidian vault structure**
   - All folders as defined above
   - Dashboard.md template
   - Company_Handbook.md with initial rules

2. **Build Email Watcher**
   - Python script connecting to Gmail API
   - Polls on schedule
   - Creates markdown files in /Needs_Action

3. **Implement Claude Brain Loop**
   - Reads /Needs_Action
   - Applies Company_Handbook rules
   - Processes tasks
   - Moves files to /Done
   - Updates Dashboard.md

4. **Add Logging**
   - Every execution logged to /Logs/YYYY-MM-DD.md

## Then (Silver)

5. **Add WhatsApp Watcher**
   - Second Python script
   - Same output format as email watcher

6. **Implement Approval Workflow**
   - Plan.md generation for complex tasks
   - Pending_Approval → Approved flow

7. **Build MCP Server**
   - Email actions (draft, send)
   - Claude calls only after approval

8. **Set Up Cron Scheduler**
   - Periodic Claude invocation
   - Autonomous operation

---

# Document History

| Date | Change |
|------|--------|
| 2026-01-20 | Initial creation — captured all discussions from hackathon planning |

---

*This document serves as the project's long-term memory. Update it whenever significant decisions are made.*
