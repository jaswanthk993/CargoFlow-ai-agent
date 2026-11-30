# CargoFlow AI
## Product Requirements Document (PRD)

**Version:** 1.0  
**Status:** Initial Product Baseline  
**Product Type:** B2B AI Agent Platform  
**Target Market:** Freight Forwarding and International Logistics  
**Primary Objective:** Automate logistics exception investigation, resolution coordination and verification.

---

## 1. Product Overview

### 1.1 Product Vision

CargoFlow AI is an autonomous logistics operations platform that identifies, investigates, coordinates and verifies shipment exceptions using AI agents.

It transforms fragmented, manual logistics operations into structured, evidence-driven workflows.

Instead of merely notifying users about delayed shipments or document discrepancies, CargoFlow AI works through the exception-resolution process.

### 1.2 Core Value Proposition

**From shipment exception detection to verified resolution — with human oversight.**

CargoFlow AI helps logistics teams:
- Detect shipment exceptions early.
- Validate shipping documents.
- Identify inconsistencies across documents and shipment records.
- Investigate the causes of exceptions.
- Recommend corrective actions.
- Prepare communications.
- Track resolution progress.
- Verify whether the issue has actually been resolved.

### 1.3 Problem Statement

Logistics operations involve multiple stakeholders, documents, carriers, schedules and communication channels.

Common operational problems include:
- Shipment delays.
- Incorrect invoice information.
- Packing list discrepancies.
- Bill of Lading inconsistencies.
- Missing documents.
- Incorrect shipment quantities.
- ETA changes.
- Customs documentation issues.
- Poor communication between stakeholders.
- Manual follow-up and delayed exception resolution.

Existing tracking systems often provide visibility without completing the operational work required to resolve exceptions.

CargoFlow AI addresses this gap.

---

## 2. Target Users

### 2.1 Primary Personas

**Persona A: Freight Forwarding Operations Manager**
- Monitors multiple shipments.
- Handles exceptions.
- Coordinates with carriers and customers.
- Needs operational visibility and reduced manual workload.

**Persona B: Logistics Coordinator**
- Validates documents.
- Follows up on shipment delays.
- Communicates with stakeholders.
- Needs automated investigation and task coordination.

**Persona C: Importer / Exporter**
- Tracks shipment progress.
- Provides shipping documents.
- Needs early warnings and resolution updates.

**Persona D: Logistics Business Owner**
- Wants operational efficiency.
- Needs performance reports.
- Wants fewer manual processes and better customer service.

---

## 3. Product Objectives

### 3.1 Primary Objectives

1. Automate shipment document extraction.
2. Detect inconsistencies across shipment records and documents.
3. Identify and classify logistics exceptions.
4. Investigate exceptions using available evidence.
5. Generate actionable resolution plans.
6. Support human-approved communication and actions.
7. Track corrective actions.
8. Verify resolution using updated evidence.
9. Maintain a complete audit trail.

### 3.2 Success Metrics

Initial MVP targets; these are hypotheses to validate, not guaranteed results.

| Metric | Initial Target |
|---|---:|
| Document extraction accuracy | ≥ 90% on supported test set |
| Critical discrepancy detection recall | ≥ 90% on labeled test set |
| Exception classification accuracy | ≥ 85% |
| Resolution plan completeness | ≥ 90% on evaluated scenarios |
| Workflow execution success | ≥ 95% on controlled test scenarios |
| Audit event coverage | 100% of agent actions |
| Human approval before external actions | 100% |
| Average investigation time | 50% reduction against measured baseline |

---

## 4. Product Scope

### 4.1 MVP Features

**Module 1: Dashboard**
- Total shipments.
- Active shipments.
- Delayed shipments.
- Open exceptions.
- Critical exceptions.
- Pending approvals.
- Recently resolved exceptions.
- Operational activity feed.

**Module 2: Shipment Management**
- Create shipment.
- Edit shipment details.
- Upload shipment documents.
- View shipment status.
- View shipment timeline.
- Link documents to shipments.
- Search and filter shipments.

**Module 3: Document Intelligence**
- Upload PDF, DOCX, XLSX and supported image files.
- Extract document text and structured fields.
- Identify document type.
- Extract invoice numbers.
- Extract shipment references.
- Extract quantities and product descriptions.
- Extract weights and dimensions.
- Extract origin and destination.
- Extract dates and other supported fields.
- Display extracted information for review.
- Preserve document provenance and extraction confidence.

**Supported document types**
- Commercial Invoice.
- Packing List.
- Bill of Lading.
- Purchase Order.
- Shipping Instructions.
- Delivery Order.
- Supporting shipment documents.

**Module 4: Document Validation**
- Compare commercial invoice against packing list.
- Compare shipment references across documents.
- Compare quantities.
- Compare weights.
- Compare product descriptions.
- Identify missing information.
- Identify inconsistent dates.
- Flag possible duplicate documents.
- Generate discrepancy reports.

**Module 5: Shipment Exception Detection**

Initial exception categories:
- Shipment delay.
- ETA change.
- Missing document.
- Document discrepancy.
- Quantity mismatch.
- Weight mismatch.
- Shipment reference mismatch.
- Customs documentation issue.
- Incomplete shipment information.

Each exception should contain:
- Exception ID.
- Shipment ID.
- Exception category.
- Severity.
- Description.
- Supporting evidence.
- Detection time.
- Current status.
- Recommended next action.

**Module 6: AI Investigation Agent**

The investigation agent should:
1. Receive an exception.
2. Retrieve related shipment information.
3. Retrieve relevant documents.
4. Review previous exception history.
5. Compare available evidence.
6. Identify likely causes.
7. Distinguish confirmed facts from assumptions.
8. Identify missing information.
9. Produce an investigation report.

The agent must not invent missing evidence.

**Module 7: Resolution Planning Agent**

Generate a structured resolution plan containing:
- Problem summary.
- Root-cause hypotheses.
- Evidence supporting each hypothesis.
- Recommended corrective actions.
- Responsible stakeholder.
- Priority.
- Expected completion time.
- Required approval.
- Verification criteria.

**Module 8: Communication Agent**

- Draft customer emails.
- Draft carrier follow-ups.
- Draft internal escalation messages.
- Include relevant shipment references.
- Include evidence-backed exception summaries.
- Support user editing.
- Require approval before sending.

The MVP may use simulated communication rather than sending real emails.

**Module 9: Resolution Tracking**

- Create corrective actions.
- Assign responsible users.
- Set deadlines.
- Update action status.
- Attach supporting evidence.
- Track pending actions.
- Escalate overdue actions.
- Record resolution outcomes.

**Module 10: Resolution Verification**

After corrective action:
1. Retrieve updated shipment data or documents.
2. Compare the new evidence against the original exception.
3. Determine whether the issue is resolved.
4. Identify remaining discrepancies.
5. Mark the exception resolved only when verification criteria are satisfied.
6. Request human review when evidence is insufficient.

**Module 11: Human Approval**

Human approval is required for:
- External communication.
- Shipment status changes that affect business records.
- Resolution decisions with material business impact.
- Any action involving external systems.
- Actions that cannot be safely reversed.

**Module 12: Audit Trail**

Record:
- Agent execution.
- Input data references.
- Retrieved evidence.
- Model outputs.
- Tool calls.
- Decisions.
- Approval requests.
- Approval outcomes.
- Actions performed.
- Verification results.
- Errors and retries.

---

## 5. Core User Workflows

### Workflow A: Shipment Creation

1. User logs in.
2. User opens shipment management.
3. User creates a shipment.
4. User enters shipment information.
5. User uploads supporting documents.
6. System processes the documents.
7. Extracted information is displayed.
8. User reviews and confirms extracted information.
9. Shipment becomes available for monitoring.

### Workflow B: Document Discrepancy Detection

1. User uploads a commercial invoice.
2. User uploads a packing list.
3. Document Intelligence Agent extracts fields.
4. Validation Agent compares the documents.
5. System detects inconsistent quantities.
6. Exception is created.
7. User receives an exception notification.
8. Investigation Agent examines supporting evidence.
9. Resolution Planning Agent generates corrective actions.
10. User reviews and approves the proposed plan.

### Workflow C: Shipment Delay Investigation

1. Shipment record receives an updated ETA or simulated delay event.
2. Monitoring Agent detects a deviation from the expected schedule.
3. System creates a shipment-delay exception.
4. Investigation Agent retrieves shipment context.
5. Agent evaluates available information.
6. Agent identifies possible causes and missing evidence.
7. Resolution Planning Agent proposes next steps.
8. Communication Agent drafts a stakeholder update.
9. User approves or edits the message.
10. Action is tracked until completion.

### Workflow D: Exception Resolution

1. Corrective action is created.
2. Responsible stakeholder is assigned.
3. Action is updated.
4. Supporting evidence is uploaded.
5. Verification Agent evaluates the evidence.
6. If verified, exception is marked resolved.
7. If not verified, the exception remains open.
8. Audit trail is updated.

---

## 6. Functional Requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-001 | User authentication | Must |
| FR-002 | Shipment creation and management | Must |
| FR-003 | Multi-format document upload | Must |
| FR-004 | Document classification | Must |
| FR-005 | Structured field extraction | Must |
| FR-006 | Document comparison | Must |
| FR-007 | Exception detection | Must |
| FR-008 | Exception classification | Must |
| FR-009 | Evidence-backed investigation | Must |
| FR-010 | Resolution plan generation | Must |
| FR-011 | Human approval workflow | Must |
| FR-012 | Corrective action tracking | Must |
| FR-013 | Resolution verification | Must |
| FR-014 | Audit trail | Must |
| FR-015 | Email draft generation | Must |
| FR-016 | Live external email delivery | Future |
| FR-017 | Real carrier integrations | Future |
| FR-018 | ERP/TMS integrations | Future |
| FR-019 | Automated real-time shipment tracking | Future |
| FR-020 | Multi-tenant enterprise administration | Future |

---

## 7. Non-Functional Requirements

### Performance
- Dashboard should load within 3 seconds under the defined MVP test load.
- Document-processing jobs must report status.
- Long-running agent tasks must execute asynchronously.
- Users must be able to view job progress.

### Reliability
- Failed tasks must be recoverable.
- Tool calls must have timeouts.
- Retry policies must prevent duplicate side effects.
- Agent executions must have unique identifiers.
- Workflow state must persist across application restarts.

### Security
- Authentication and role-based access control.
- Secure document storage.
- File type and file size validation.
- Protection against malicious document uploads.
- Encryption in transit.
- Secrets stored outside source code.
- Audit logging.
- No exposure of one customer's data to another.

### Explainability
- Important decisions must reference supporting evidence.
- Confidence must be represented honestly.
- Missing evidence must be identified.
- AI-generated recommendations must be distinguishable from confirmed facts.

### Maintainability
- Modular backend architecture.
- Separation of agents, tools and workflows.
- Versioned API contracts.
- Automated tests.
- Structured logging.
- Environment-based configuration.

---

## 8. AI Agent Requirements

CargoFlow AI must implement operational agents rather than simply provide a chatbot.

### Required agents

1. **Document Intelligence Agent**
   - Classifies documents.
   - Extracts structured information.
   - Returns field-level provenance and confidence.

2. **Validation Agent**
   - Compares extracted data.
   - Identifies inconsistencies.
   - Applies deterministic validation rules.

3. **Monitoring Agent**
   - Processes shipment events.
   - Detects deviations.
   - Creates exception candidates.

4. **Investigation Agent**
   - Retrieves contextual information.
   - Evaluates evidence.
   - Identifies likely causes and information gaps.

5. **Resolution Planning Agent**
   - Creates corrective action plans.
   - Defines responsible stakeholders.
   - Specifies verification requirements.

6. **Communication Agent**
   - Drafts context-aware messages.
   - Requires approval before external sending.

7. **Verification Agent**
   - Checks whether corrective actions resolved the original exception.

### Agent operating principles

- Agents must use authorized tools.
- Agent actions must be logged.
- Agents must distinguish evidence from inference.
- Agents must not fabricate shipment information.
- Agents must request human approval for consequential actions.
- Agents must verify outcomes.
- Agents must support retries and failure recovery.

---

## 9. MVP Exclusions

The initial MVP will not include:
- Direct customs filing.
- Autonomous payment processing.
- Autonomous shipment booking.
- Unapproved external email sending.
- Production carrier API integrations.
- Live GPS tracking.
- Automated legal or regulatory declarations.
- Fully autonomous decisions with financial or contractual consequences.

---

## 10. Acceptance Criteria

The MVP is considered functionally complete when:

1. A user can create a shipment.
2. A user can upload supported shipping documents.
3. The system extracts structured information.
4. The user can inspect and correct extracted fields.
5. The system compares at least two related documents.
6. The system identifies a deliberately inserted discrepancy.
7. The system creates an exception.
8. The Investigation Agent retrieves supporting evidence.
9. The Resolution Planning Agent produces a structured plan.
10. The Communication Agent drafts a message.
11. A user can approve or reject the proposed action.
12. A corrective action can be tracked.
13. The Verification Agent evaluates new evidence.
14. The exception status changes only after valid verification.
15. The entire process is available in the audit trail.

---

## 11. Proposed Hackathon Demonstration

**Scenario: Shipment documentation discrepancy**

A shipment contains:
- Commercial Invoice: 1,000 units.
- Packing List: 950 units.
- Bill of Lading: 950 units.

Demonstration sequence:

1. Upload the three documents.
2. Show structured extraction.
3. Show the cross-document comparison.
4. Detect the 50-unit discrepancy.
5. Create a critical or high-priority exception according to configured rules.
6. Run the Investigation Agent.
7. Show evidence supporting the discrepancy.
8. Generate a corrective action plan.
9. Generate a customer or supplier email draft.
10. Approve the proposed action.
11. Upload corrected evidence.
12. Run resolution verification.
13. Show the exception marked resolved.
14. Open the audit trail.

The demo must use clearly labeled synthetic shipment data and must not imply that simulated carrier or customs integrations are real.

---

## 12. Product Roadmap

**Phase 1 — Core MVP**
- Authentication.
- Dashboard.
- Shipment management.
- Document uploads.
- Extraction.
- Validation.
- Exception management.
- Investigation.
- Resolution planning.
- Human approval.
- Audit trail.

**Phase 2 — Operational Automation**
- Communication workflows.
- Corrective action assignment.
- Resolution verification.
- Notifications.
- Operational analytics.

**Phase 3 — Production Integrations**
- Carrier APIs.
- TMS integrations.
- ERP integrations.
- Email integration.
- Webhook ingestion.
- Enterprise identity integration.

**Phase 4 — Enterprise Expansion**
- Multi-tenant architecture.
- Advanced permissions.
- Customer-specific workflows.
- Advanced analytics.
- Configurable automation policies.

---

## 13. Product Success Definition

CargoFlow AI succeeds when it demonstrates that it can do more than identify logistics problems.

It must show that it can:
- Understand the exception.
- Investigate the available evidence.
- Plan a corrective action.
- Coordinate the next step.
- Obtain approval when required.
- Verify the outcome.
- Preserve a traceable record of the entire workflow.

**Product principle: An exception is not resolved because an AI agent says it is resolved. It is resolved only when the required evidence supports that conclusion.**
