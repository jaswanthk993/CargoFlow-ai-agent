# CargoFlow AI
## Design Requirements Document (DRD)

**Version:** 1.0  
**Status:** Initial Technical Design Baseline  
**Architecture:** Modular Monolith with Agent Orchestration  
**Backend:** Python + FastAPI  
**Frontend:** React + TypeScript + Vite  
**Database:** PostgreSQL  
**AI Runtime:** Gemini API  
**Document Processing:** Python document-processing libraries

---

## 1. Technical Overview

CargoFlow AI will be designed as a modular, integration-ready application.

The initial architecture will use a modular monolith rather than premature microservices.

The system will separate:
- User interface.
- API layer.
- Business logic.
- Agent orchestration.
- Individual agent implementations.
- Tool execution.
- Workflow management.
- Data persistence.
- Document processing.
- Audit and observability.

The architecture must allow individual agents and integration adapters to evolve without requiring a complete application rewrite.

---

## 2. High-Level Architecture

### 2.1 Architecture Components

**Frontend**
- React.
- TypeScript.
- Vite.
- Tailwind CSS.
- shadcn/ui.
- Recharts.

**Backend**
- Python.
- FastAPI.
- Pydantic.
- SQLAlchemy.
- Alembic.
- PostgreSQL.

**AI and Agent Layer**
- Gemini API.
- Agent Orchestrator.
- Agent Registry.
- Tool Registry.
- Workflow Engine.
- Memory and Context Manager.
- Approval Manager.
- Evidence Manager.

**Document Processing**
- PyMuPDF.
- python-docx.
- openpyxl.
- Pillow.
- OCR adapter for scanned documents (Gemini multimodal via `AIProvider` for MVP; pluggable local OCR).

**Background Processing**
- Background job worker (FastAPI async background execution backed by PostgreSQL workflow/job state for MVP; Redis/Celery-ready).
- PostgreSQL-backed workflow state.

**Testing**
- Pytest.
- Playwright.
- API integration tests.
- Agent evaluation tests.

---

## 3. System Architecture Diagram

```mermaid
flowchart TB
    U[Operations User] --> FE[React Frontend]
    FE --> API[FastAPI Backend]

    API --> AUTH[Authentication and RBAC]
    API --> SHIP[Shipment Service]
    API --> DOC[Document Service]
    API --> EXC[Exception Service]
    API --> WF[Workflow Service]

    SHIP --> DB[(PostgreSQL)]
    DOC --> FILES[(Document Storage)]
    EXC --> DB
    WF --> DB

    WF --> ORCH[Agent Orchestrator]

    ORCH --> REG[Agent Registry]
    ORCH --> CTX[Context Manager]
    ORCH --> APPROVAL[Approval Manager]
    ORCH --> EVIDENCE[Evidence Manager]

    REG --> DAI[Document Intelligence Agent]
    REG --> VAL[Validation Agent]
    REG --> MON[Monitoring Agent]
    REG --> INV[Investigation Agent]
    REG --> PLAN[Resolution Planning Agent]
    REG --> COM[Communication Agent]
    REG --> VER[Verification Agent]

    DAI --> GEM[Gemini API]
    INV --> GEM
    PLAN --> GEM
    COM --> GEM

    DAI --> TOOLS[Authorized Tool Registry]
    VAL --> TOOLS
    MON --> TOOLS
    INV --> TOOLS
    PLAN --> TOOLS
    VER --> TOOLS

    TOOLS --> DB
    TOOLS --> FILES

    ORCH --> AUDIT[Audit Logger]
    AUDIT --> DB
```

---

## 4. Backend Module Structure

```text
backend/
│
├── app/
│   ├── main.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── database.py
│   │   ├── logging.py
│   │   └── exceptions.py
│   │
│   ├── api/
│   │   ├── v1/
│   │   │   ├── auth.py
│   │   │   ├── shipments.py
│   │   │   ├── documents.py
│   │   │   ├── exceptions.py
│   │   │   ├── agents.py
│   │   │   ├── approvals.py
│   │   │   ├── actions.py
│   │   │   └── dashboard.py
│   │
│   ├── models/
│   │   ├── organization.py
│   │   ├── user.py
│   │   ├── shipment.py
│   │   ├── shipment_event.py
│   │   ├── document.py
│   │   ├── extracted_field.py
│   │   ├── exception.py
│   │   ├── workflow.py
│   │   ├── investigation.py
│   │   ├── resolution_plan.py
│   │   ├── communication_draft.py
│   │   ├── corrective_action.py
│   │   ├── approval.py
│   │   ├── agent_run.py
│   │   └── audit_event.py
│   │
│   ├── schemas/
│   ├── services/
│   ├── agents/
│   ├── tools/
│   ├── workflows/
│   ├── integrations/
│   ├── storage/
│   └── tests/
│
├── alembic/
├── requirements.txt
├── .env.example
└── README.md
```

---

## 5. Agent Architecture

### 5.1 Base Agent Contract
Every agent receives `run_id`, `workflow_id`, `shipment_id`, `task`, `context` and returns `status`, `result`, `evidence_ids`, `warnings`. All outputs are validated against Pydantic schemas before persistence.

### 5.2–5.8 Agents
- **Document Intelligence Agent:** Classify documents, extract structured fields, normalize dates/quantities, preserve page/region provenance and confidence.
- **Validation Agent:** Compare extracted fields deterministically in Python; flag discrepancies.
- **Monitoring Agent:** Process shipment events, detect ETA/milestone deviations, create exception candidates.
- **Investigation Agent:** Retrieve context, distinguish confirmed facts vs. hypotheses vs. missing information.
- **Resolution Planning Agent:** Generate structured corrective action plans with stakeholders, deadlines, approvals, and verification criteria.
- **Communication Agent:** Draft evidence-backed stakeholder messages (draft-only until approved).
- **Verification Agent:** Re-evaluate updated evidence against verification criteria before resolving exceptions.

---

## 6. Agent Orchestration & Workflow State Model

Controlled, stateful orchestration (`CREATED`, `DOCUMENT_PROCESSING`, `EXTRACTION_REVIEW`, `VALIDATION`, `EXCEPTION_CREATED`, `INVESTIGATION`, `PLAN_PENDING_APPROVAL`, `PLAN_APPROVED`, `ACTION_IN_PROGRESS`, `VERIFICATION_PENDING`, `RESOLVED`, `FAILED`, `CANCELLED`).

---

## 7. Database Design (PostgreSQL + SQLAlchemy + Alembic)

Core tables:
- `organizations`
- `users`
- `shipments`
- `shipment_events` *(added to support shipment timeline & Monitoring Agent)*
- `documents`
- `extracted_fields`
- `exceptions`
- `workflows` *(added to persist workflow state across restarts per Section 6.3 & 7)*
- `investigations`
- `resolution_plans`
- `communication_drafts` *(added to support PRD Module 8 draft/edit/approve workflow)*
- `corrective_actions`
- `approvals`
- `agent_runs`
- `audit_events`

Requirements: UUID primary keys, UTC timestamps, foreign keys, indexes on shipment references and exception status, organization-level isolation.

---

## 8. API Design (`/api/v1`)

Versioned REST endpoints for Auth, Shipments, Documents, Exceptions, Workflows/Agents, Approvals, Corrective Actions, Communication Drafts, Dashboard, and Audit Events.

---

## 9. Frontend Design Requirements

Main navigation: Dashboard, Shipments, Documents, Exceptions, AI Agent Activity, Approvals, Corrective Actions, Audit Logs, Settings.

---

## 10. Architectural Deviations / Clarifications Log
- **Added `workflows`, `shipment_events`, and `communication_drafts` tables:** Required to fulfill DRD Sections 6.3, 8, and PRD Modules 2 & 8 cleanly in PostgreSQL.
- **OCR Adapter:** Uses Gemini multimodal via `AIProvider` for scanned PDFs/images when no local Tesseract binary is present, with explicit confidence & provenance reporting.
- **Async Worker (MVP):** Uses FastAPI background tasks with PostgreSQL-persisted workflow/job state rather than requiring Redis/Celery locally.
