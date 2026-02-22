# Research Summary: Silver Tier Core

**Feature**: Silver Tier Core — Human-in-the-Loop Approval System
**Date**: 2026-01-25
**Branch**: `002-silver-core`

## Research Methodology

Analyzed WhatsApp integration options, MCP server capabilities, and approval workflow patterns to extend Bronze MVP with minimal complexity while maintaining safety and usability.

## Key Research Areas

### 1. WhatsApp Integration Strategy

**Option A: Dummy/Simulated Watcher**
- **Description**: Test-only watcher that creates simulated WhatsApp message files for workflow validation
- **Pros**: No external dependencies, no API credentials, simple to implement
- **Cons**: Not real WhatsApp integration, requires manual test file creation for demos
- **Reliability**: High - controlled test environment
- **Setup Complexity**: Low - Python script only

**Option B: whatsapp-web.js (unofficial)**
- **Description**: JavaScript library that uses WhatsApp Web via Puppeteer
- **Pros**: Real WhatsApp integration, works with personal accounts
- **Cons**: Unofficial, browser automation complexity, session persistence issues
- **Reliability**: Medium - depends on WhatsApp Web stability
- **Setup Complexity**: Medium - requires Node.js/Puppeteer setup

**Decision**: **Option A (Dummy/Simulated Watcher)**
- **Rationale**: Minimize complexity for Silver MVP, focus on approval workflow not WhatsApp integration
- **Alternative Considered**: whatsapp-web.js rejected as premature optimization for Silver
- **Trade-off**: Accept simulated WhatsApp for Silver; real integration can be Gold feature

### 2. MCP Server for Email Actions

**Option A: Use Existing Claude Code MCP Server**
- **Description**: Leverage built-in Claude Code MCP capabilities for email
- **Pros**: No setup needed, already available, integrates with Claude
- **Cons**: Limited to Claude Code's MCP implementation
- **Capabilities**: Email sending, drafting, basic email actions

**Option B: Build Custom MCP Server**
- **Description**: Create dedicated MCP server for email actions
- **Pros**: Full control, extensible, can add other actions
- **Cons**: Additional development, maintenance overhead
- **Capabilities**: Customizable but requires development

**Decision**: **Option A (Use Existing Claude Code MCP Server)**
- **Rationale**: Minimize development, leverage existing capabilities
- **Alternative Considered**: Custom server rejected as premature optimization
- **Trade-off**: Accept Claude Code MCP limitations for simplicity; can extend later

### 3. Plan.md Format Design

**Requirements**:
1. Human-readable in Obsidian
2. Contains enough detail for approval decision
3. Structured for consistency
4. Links back to original task

**Proposed Structure**:
```markdown
# Plan: [Task Title]

## Original Task
- **Source**: [email/whatsapp]
- **Received**: [timestamp]
- **Request**: [brief description]

## Proposed Action Steps
1. [Step 1]
2. [Step 2]
3. [Step 3]

## Risks & Considerations
- [Risk 1]
- [Risk 2]

## Expected Outcomes
- [Outcome 1]
- [Outcome 2]

## Approval Required For
- [Specific action requiring approval]
```

**Decision**: **Adopt structured markdown format**
- **Rationale**: Balances structure with flexibility, fits Obsidian workflow
- **Validation**: Human reviewers can quickly assess proposed actions

### 4. Approval Workflow Implementation

**Option A: File Movement Only**
- **Description**: Use folder movement as approval mechanism
- **Pros**: Consistent with Bronze, no new UI, simple
- **Cons**: Limited metadata about approval decisions

**Option B: Approval Metadata Files**
- **Description**: Create separate approval metadata files
- **Pros**: Rich approval data, audit trail
- **Cons**: More complex, additional files

**Decision**: **Option A (File Movement Only)**
- **Rationale**: Simplicity, consistency with existing paradigm
- **Alternative Considered**: Metadata files rejected as over-engineering
- **Trade-off**: Simpler implementation with basic approval tracking

### 5. WhatsApp Dummy Watcher Design

**Design**: Simulated watcher for testing approval workflow with WhatsApp-like tasks

**Implementation**:
1. **File generation**: Creates `whatsapp_YYYY-MM-DD_test-message.md` files in `/Needs_Action/`
2. **Content simulation**: Test messages with varying sensitivity levels
3. **Control mechanism**: Environment variable toggle (`WHATSAPP_DUMMY_ENABLED=true`)
4. **Test scenarios**: Sensitive vs simple WhatsApp message simulation

**Rationale**: Allows testing WhatsApp task flow without real WhatsApp integration complexity

### 6. MCP Failure Handling

**Failure Scenarios**:
1. MCP server unavailable
2. Email send fails
3. Network issues

**Handling Strategy**:
- **Immediate**: Log error with details
- **Task State**: Leave in `/Approved/` folder with "retry needed" note
- **Retry Logic**: Next brain loop attempts execution again
- **Alerting**: Log entry alerts user to manual intervention if persistent

**Decision**: **Graceful degradation with manual fallback**
- **Rationale**: Safer than automatic retry loops, gives user control
- **Implementation**: Error logging + task state preservation

## Open Questions Resolved

### Q1: WhatsApp Integration Strategy for Silver?
**Resolution**: Dummy/simulated watcher only. Real WhatsApp integration deferred to maintain focus on approval workflow.

### Q2: MCP Server Setup Requirements?
**Resolution**: Use existing Claude Code MCP server - no additional setup needed.

### Q3: Cron Frequency for Silver?
**Resolution**: Maintain 5-minute polling (same as Bronze) - sufficient for approval workflow.

### Q4: Plan.md Complexity Level?
**Resolution**: Structured but not overly complex - enough for approval decision without overwhelming.

## Integration Considerations

### WhatsApp Dummy + Email Coexistence
- Dummy watcher runs only when enabled (test mode)
- Task files distinguished by source prefix: `whatsapp_` vs `email_`
- Brain processes both sources equally based on content
- Dummy watcher can be disabled without affecting email workflow

### Approval Workflow Integration
- Extends Bronze workflow: `/Needs_Action/` → `/Pending_Approval/` → `/Approved/` → `/Done/`
- Simple tasks bypass approval (continue Bronze behavior)
- Sensitive tasks require approval path

### Dashboard Extensions
- Add `/Pending_Approval/` and `/Approved/` folder counts
- Maintain existing Bronze dashboard sections
- Update frequency: every brain loop cycle

## Risk Assessment

### Technical Risks
1. **Approval workflow complexity**: Mitigation - keep simple file movement paradigm
2. **MCP server limitations**: Mitigation - start with basic email actions, expand later
3. **Bronze regression**: Mitigation - explicit regression testing, preserve Bronze behavior

### Security Considerations
1. **Approval bypass prevention**: System must never auto-execute from `/Pending_Approval/`
2. **Audit trail**: All approval decisions logged in daily logs
3. **MCP server security**: Use existing Claude Code MCP security model

## Conclusion

Silver tier can be implemented as a minimal extension of Bronze:
1. WhatsApp watcher following email watcher pattern
2. Approval workflow using existing file movement
3. MCP integration using existing Claude Code capabilities
4. Dashboard extensions for visibility

All design decisions prioritize simplicity, consistency with Bronze, and maintaining the core philosophy of the Digital FTE system.