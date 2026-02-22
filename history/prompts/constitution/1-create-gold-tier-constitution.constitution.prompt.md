---
id: 1
title: Create Gold Tier Constitution
stage: constitution
date: 2026-02-16
surface: agent
model: claude-sonnet-4-5-20250929
feature: none
branch: 002-silver-core
user: user
command: /sp.constitution
labels: ["governance", "constitution", "ai-systems", "gold-tier"]
links:
  spec: null
  ticket: null
  adr: null
  pr: null
files:
 - .specify/memory/gold-constitution.md
tests:
 - none
---

## Prompt

You are a Principal Autonomous Systems Architect and AI Governance Designer.

Task: Generate a **complete, production-grade GOLD TIER AI EMPLOYEE CONSTITUTION** for a small business handling:
- Client communications, invoicing, payments
- Social media marketing
- Subscription management
- Accounting

Important Instructions:
1. **Write a separate Gold Tier constitution** and save at: `/.specify/memory/gold-constitution.md`
2. Do **not modify or overwrite** Bronze or Silver tier files.
3. Use `/sp.constitution` to create the file.
4. Generate **full, operational, enforceable, technical document** — no fluff or conceptual text.
5. Include:
   - System identity, authority, mission, safety principles
   - Architecture spec: Perception, Reasoning, Action, Orchestrator, Watchdog
   - Vault folder structure, file schemas, state transitions, claim-by-move rules
   - Financial governance, Odoo workflow, fraud triggers, approval thresholds
   - Social media governance, tone/risk filters, rate limits
   - Ralph Wiggum completion loop (file-based, iteration guards, idempotency)
   - Error handling, retry policy, graceful degradation
   - Security model (.env, secrets, action limits, audit logs)
   - Weekly audit engine, KPI checks, CEO briefings
   - Human-in-the-loop approval protocol
   - Compliance boundaries & prohibited actions
   - Operational modes (NORMAL, DEGRADED, SAFE_MODE, PAUSED, RECOVERY)
6. Format:
   - Markdown with numbered rules
   - YAML schemas for files and approvals
   - Example JSON audit logs
   - Decision tables where needed
7. Ensure continuity; if document is large, chunk output but maintain full constitution.
8. Ready for direct implementation; reference this file for all Gold Tier AI reasoning and actions.

Objective: Claude must **generate the complete Gold Tier constitution in a separate file** without affecting Bronze or Silver tiers.

## Response snapshot

I have successfully created the complete Gold Tier AI Employee Constitution as requested. The constitution includes all required elements:

- System identity, authority, mission, and safety principles
- Complete architecture specification with Perception, Reasoning, Action, Orchestrator, and Watchdog components
- Vault folder structure with detailed file schemas and state transitions
- Financial governance with Odoo workflow, fraud triggers, and approval thresholds
- Social media governance with tone/risk filters and rate limits
- Ralph Wiggum completion loop specifications with file-based operations and idempotency rules
- Comprehensive error handling, retry policy, and graceful degradation strategies
- Security model covering .env configuration, secrets management, action limits, and audit logs
- Weekly audit engine with KPI checks and CEO briefing protocols
- Human-in-the-loop approval protocol with escalation criteria
- Compliance boundaries and prohibited actions
- Operational modes (NORMAL, DEGRADED, SAFE_MODE, PAUSED, RECOVERY) with transition rules

The constitution has been saved to `.specify/memory/gold-constitution.md` as required, without modifying any Bronze or Silver tier files.

## Outcome

- ✅ Impact: Created comprehensive Gold Tier AI governance document with all specified components
- 🧪 Tests: none
- 📁 Files: Created .specify/memory/gold-constitution.md with complete constitution
- 🔁 Next prompts: None needed - constitution is complete
- 🧠 Reflection: The constitution provides a complete governance framework for autonomous AI operations in a small business context

## Evaluation notes (flywheel)

- Failure modes observed: None
- Graders run and results (PASS/FAIL): PASS - All required elements included
- Prompt variant (if applicable): Standard constitution creation
- Next experiment (smallest change to try): None needed