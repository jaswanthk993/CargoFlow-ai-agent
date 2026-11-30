# CargoFlow AI — System Architecture

CargoFlow AI is a modular monolith built for **evidence-driven logistics exception detection, investigation, coordination, human-governed resolution, and verification**.

## High-Level Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite SPA<br/>(Nginx Reverse Proxy / Vite Dev Proxy)"] -->|/api/v1| MW["FastAPI Middleware<br/>SecurityHeaders + X-Request-ID + CORS"]
    MW --> RL["RateLimiterBackend<br/>(Redis Lua Sliding Window / Local Memory)"]
    MW --> API["FastAPI v1 Routers<br/>Auth / Shipments / Docs / Exceptions / Resolutions / Agents / Jobs / Metrics"]
    API --> AV["ClamAVScanner (TCP INSTREAM)<br/>Quarantine & Fail-Closed Guard"]
    API --> SVC["Domain Services<br/>ValidationService (Deterministic Rules)<br/>ResolutionService (Atomic SQL Approvals + Gate)"]
    API --> ORCH["AgentOrchestrator + Workflow State Machine"]
    ORCH --> AGENTS["7 Controlled Agents<br/>DocIntel | Validation | Monitoring | Investigation | Plan | Comms | Verification"]
    AGENTS --> AI["AIProvider Abstraction<br/>Gemini (Prod Primary) | Ollama | LocalOpenAI | LocalDeterministic (Dev/Test)"]
    API & ORCH --> WORKER["Background Worker (app.worker)<br/>Redis List + Persistent BackgroundJob Retries / Dead Letter"]
    SVC & ORCH & WORKER --> DB["SQLAlchemy 2.0 + Alembic (0001-0007)<br/>PostgreSQL 16 (Prod) / SQLite (Local Dev)"]
    API & WORKER --> STORE["BaseStorage<br/>S3StorageBackend (boto3) / LocalStorageBackend"]
```

## Seven-Agent Design & Safeguards

1. **Document Intelligence Agent** (`backend/app/agents/operational_agents.py`, `document_service.py`, `document_parser.py`): Extracts structured fields with page provenance and confidence across PDF, DOCX, XLSX, CSV, PNG, JPEG (`PyMuPDF` + offline `RapidOCR` fallback).
2. **Validation Agent** (`validation_service.py`): Evaluates quantity, weight, shipment reference, product description, companion document completeness, duplicate checksums, and cross-document date variance (`> 14` days) deterministically in Python—never relying on LLM arithmetic.
3. **Monitoring Agent** (`exception_service.py`): Detects carrier delay and ETA shift anomalies from recorded `ShipmentEvent` timelines.
4. **Investigation Agent** (`resolution_agents.py`): Uses authorized tools (`ToolRegistry`) to inspect shipment, document, and exception history; enforces a server-side filter demoting any LLM `confirmed_facts[].evidence_id` missing from retrieved tool context into `hypotheses`.
5. **Resolution Planning Agent** (`resolution_agents.py`): Produces versioned `ResolutionPlan` records with stakeholders, verification criteria, and mandatory `Approval` gate.
6. **Communication Agent** (`resolution_agents.py`): Generates evidence-referenced `CommunicationDraft` messages (`customer_email`, `carrier_followup`, `internal_escalation`) gated by human approval (`pending_approval` until `ops_manager` or `admin` approves).
7. **Verification Agent** (`verification_agent.py`): Enforces closed-loop closure—verifying all corrective actions are `completed` with attached evidence, delay milestones are reconciled, and cross-document validation returns zero open discrepancies before transitioning the exception and workflow to `RESOLVED`.
