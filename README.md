# CargoFlow AI

**Enterprise Autonomous Logistics Exception Investigation, Coordination & Verification Platform**

> **Core Engineering Principle:** *An exception is never marked resolved because an AI agent claims it is resolved. It is closed only when approved corrective actions are executed, supporting evidence is verified against the target shipment, and deterministic cross-document re-validation passes with zero remaining discrepancies.*

[![Backend Tests](https://img.shields.io/badge/pytest-49%20passed-16a34a)](#9-automated-testing--quality-gates)
[![Frontend E2E](https://img.shields.io/badge/playwright-3%20E2E%20passed-16a34a)](#9-automated-testing--quality-gates)
[![TypeScript](https://img.shields.io/badge/TypeScript-0%20errors-2563eb)](#9-automated-testing--quality-gates)
[![Migrations](https://img.shields.io/badge/Alembic-0001--0011-0f172a)](#8-database-schema--migrations)

---

## Table of Contents

1. [Executive Overview](#1-executive-overview)
2. [End-to-End Resolution Lifecycle](#2-end-to-end-resolution-lifecycle)
3. [System Architecture](#3-system-architecture)
4. [Seven-Agent Architecture & Tool Governance](#4-seven-agent-architecture--tool-governance)
5. [Enterprise Security, Governance & Reliability](#5-enterprise-security-governance--reliability)
6. [Quick Start & Deployment](#6-quick-start--deployment)
7. [One-Click Dubai Logistics Demo (`CF-DXB-2026-001`)](#7-one-click-dubai-logistics-demo-cf-dxb-2026-001)
8. [Database Schema & Migrations](#8-database-schema--migrations)
9. [Automated Testing & Quality Gates](#9-automated-testing--quality-gates)
10. [API Reference (`/api/v1`)](#10-api-reference-apiv1)
11. [Documentation Index](#11-documentation-index)
12. [Honest Operational Boundaries](#12-honest-operational-boundaries)

---

## 1. Executive Overview

Global freight forwarding, customs brokerage, and import/export operations lose millions of dollars annually in the operational gap between **detecting a shipment problem** and **proving it was resolved**:

- A supplier's **Commercial Invoice** bills `500 units`, while the warehouse **Packing List** and carrier **Bill of Lading** ship `450 units`.
- Vessel berth congestion shifts **ETA by 48+ hours**, triggering downstream detention, demurrage, and customs hold risks.
- Coordinators manually reconcile PDFs, spreadsheets, and email threads without a unified evidence chain, approval gate, or verification proof.

**CargoFlow AI** is not a shipment-tracking dashboard or a generic logistics chatbot. It is a **human-governed, evidence-driven multi-agent platform** built to execute the full operational resolution loop:

$$\text{Detect} \rightarrow \text{Investigate} \rightarrow \text{Plan} \rightarrow \text{Approve} \rightarrow \text{Execute} \rightarrow \text{Collect Evidence} \rightarrow \text{Verify} \rightarrow \text{Resolve} \rightarrow \text{Audit}$$

### Key Differentiators
- **Deterministic Math + Grounded AI:** Quantitative checks (quantity variance, gross weight variance, date gaps, reference mismatches) run deterministically in Python—never delegated to LLM arithmetic. LLM outputs are Pydantic-validated and grounded against real `evidence_id` references.
- **Mandatory Human-in-the-Loop Governance:** Resolution plans and external communications cannot be executed or dispatched without explicit `ops_manager` or `admin` approval.
- **Evidence-Gated Closure:** `VerificationAgent` evaluates structured criteria (`resolution_plan_approved`, `corrective_actions_completed`, `completion_evidence_verified`, `cross_document_revalidation_clean`, and `post_exception_eta_or_arrival_event`) and blocks premature closure when discrepancies persist.
- **Hybrid Cloud + 100% Offline Execution:** Supports **Google Gemini** (`AI_PROVIDER=gemini`) for production, **Ollama** / **llama.cpp** for air-gapped local LLMs, and **LocalDeterministicProvider + RapidOCR** for zero-dependency offline demos.

---

## 2. End-to-End Resolution Lifecycle

| Stage | Component | Behavior & Controls |
|---|---|---|
| **1. Detection** | `DocumentIntelligenceAgent`, `ValidationAgent`, `MonitoringAgent` | Extracts fields with page/snippet provenance; compares Invoice, Packing List, and Bill of Lading; monitors ETA/status anomalies without creating duplicate open exceptions. |
| **2. Investigation** | `InvestigationAgent` | Retrieves shipment context, documents, and exception history; separates **Confirmed Facts** (citing verified `evidence_id`s) from **Hypotheses** and **Missing Information**. |
| **3. Resolution Planning** | `ResolutionPlanningAgent` | Generates versioned corrective actions with rationale, responsible stakeholder, dependencies, risks, alternatives, objective verification criteria, and honest financial exposure (`Unknown` when unit values are absent). |
| **4. Human Approval** | Approval Center (`ops_manager` / `admin`) | Atomic approval decisions (`409` on duplicate decision, `403` for unauthorized roles) with reviewer identity, timestamp, and comments. |
| **5. Action Execution** | `POST /actions/{id}/execute` | Executes approved corrective actions (`approval_reference` required), prevents duplicate execution (`409`), records input/output evidence, and labels simulated integrations (`is_simulated=True`). |
| **6. Verification** | `VerificationAgent` | Validates that attached evidence documents belong to the same shipment/org and re-runs deterministic cross-document validation. Returns `criteria_evaluated`, `criteria_passed`, `criteria_failed`. |
| **7. Closure & Audit** | `Workflow` Engine + `AuditEvent` | Transitions exception and workflow to `RESOLVED` **only** when all criteria pass; preserves an immutable audit trail from intake to closure. |

---

## 3. System Architecture

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Vite SPA"] -->|"/api/v1/*"| API["FastAPI Modular Monolith"]
    API --> AUTH["JWT + RBAC + Org Isolation + Redis Rate Limiter"]
    API --> ORCH["AgentOrchestrator & Workflow State Machine"]
    ORCH --> AGENTS["7 Bounded Agents + ToolRegistry"]
    AGENTS --> VAL["Deterministic ValidationService + AutomationPolicy"]
    AGENTS --> AI["AIProvider (Gemini / Ollama / LocalOpenAI / Deterministic)"]
    API --> DOCS["PyMuPDF / DOCX / XLSX / RapidOCR + ClamAV"]
    API --> STORE["StorageBackend (Local / S3-MinIO)"]
    API --> DB[("PostgreSQL 16 / SQLite + Alembic 0001-0011")]
    API --> WORKER["Redis + BackgroundJob Worker"]
    API --> INT["Webhooks (HMAC-SHA256) / CarrierAdapter / SMTP / OIDC SSO"]
```

### Technology Stack
- **Frontend:** React 19, TypeScript, Vite 6, Tailwind CSS v4, TanStack Query, React Router, Playwright (Chromium E2E).
- **Backend:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`0001`–`0011`).
- **Database:** PostgreSQL 16 (production/Docker) with connection pooling; SQLite (local dev/test).
- **AI & OCR:** Google Gemini (`google-genai`), Ollama, OpenAI-compatible local servers, `LocalDeterministicProvider`, `PyMuPDF`, `python-docx`, `openpyxl`, `Pillow`, `rapidocr-onnxruntime`.
- **Infrastructure & Security:** Docker & Docker Compose, Nginx reverse proxy, Redis 7 (rate limiting & job queue), ClamAV (`zINSTREAM` malware scanning), S3/MinIO object storage (`boto3`).

---

## 4. Seven-Agent Architecture & Tool Governance

Every agent executes under `AgentOrchestrator` with an explicit `allowed_tools` allowlist enforced by `ToolRegistry`, full `AgentRun` I/O logging (`input_reference`, `output_reference`, `tool_calls`, `evidence_ids`, `model_name`), and correlation IDs.

| # | Agent | Responsibility | Authorized Tools |
|---|---|---|---|
| 1 | `document_intelligence_agent` | Multi-format text/OCR extraction & field provenance | `process_shipment_documents`, `get_shipment_documents` |
| 2 | `validation_agent` | Deterministic cross-document reconciliation & policy thresholds | `run_cross_document_validation`, `get_shipment_documents` |
| 3 | `monitoring_agent` | Shipment status, ETA slippage & milestone anomaly detection | `get_shipment_context`, `evaluate_shipment_monitoring` |
| 4 | `investigation_agent` | Root-cause analysis grounded in verified `evidence_id`s | `get_shipment_context`, `get_shipment_documents`, `get_exception_history` |
| 5 | `resolution_planning_agent` | Actionable remediation plans, risks, dependencies & criteria | `get_shipment_context`, `get_exception_history` |
| 6 | `communication_agent` | Evidence-backed customer, carrier & internal escalation drafts | `get_shipment_context`, `get_shipment_documents`, `get_exception_history` |
| 7 | `verification_agent` | Independent criteria & re-validation gate before closure | `get_shipment_context`, `get_shipment_documents`, `get_exception_history`, `evaluate_resolution_criteria` |

---

## 5. Enterprise Security, Governance & Reliability

- **Multi-Tenant Isolation:** Every database query filters by `organization_id`. Cross-tenant requests return `404 Not Found` to prevent resource enumeration.
- **Role-Based Access Control (RBAC):** Four roles (`admin`, `ops_manager`, `coordinator`, `customer`). Only `ops_manager` and `admin` can approve/reject plans or dispatch communications; only `admin` can modify `AutomationPolicy` or manage organization users.
- **Untrusted Document Isolation:** Extracted text is fenced inside `<UNTRUSTED_DOCUMENT_CONTENT>` delimiters; prompt instructions inside uploaded PDFs cannot override system rules or grant tool access.
- **Upload & Malware Hardening:** Streaming size limits (`MAX_UPLOAD_SIZE_MB`), magic-byte signature verification, OOXML zip-bomb protection, PDF page limits (`MAX_PDF_PAGES`), image pixel limits (`MAX_IMAGE_PIXELS`), and fail-closed ClamAV `zINSTREAM` scanning with quarantine isolation.
- **Rate Limiting & Session Revocation:** Sliding-window login rate limiting (atomic Redis Lua script with fail-closed `503` option) and JWT `jti` revocation on logout.
- **No Silent AI Fallback in Production:** `APP_ENV=production` rejects `local`/`mock` AI providers, requires `GEMINI_API_KEY` (when `AI_PROVIDER=gemini`), strong 32+ char `SECRET_KEY`, PostgreSQL `DATABASE_URL`, and Redis.
- **Webhook & Action Safeguards:** Inbound webhooks verify HMAC-SHA256 signatures (`X-CargoFlow-Signature`) and deduplicate by `external_event_id`. Corrective actions block unapproved or duplicate execution (`409 Conflict`).

---

## 6. Quick Start & Deployment

### Option A: One-Command Local Launch (100% Offline)
From the repository root:
```powershell
.\start_local.ps1
```
Starts FastAPI (`http://127.0.0.1:8000`) and Vite (`http://localhost:5173`) using SQLite, local RapidOCR, and `LocalDeterministicProvider`.

### Option B: Manual Backend + Frontend Setup
**Backend:**
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.core.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Frontend (separate terminal):**
```powershell
cd frontend
npm install
npm run dev
```

### Option C: Production-Like Docker Compose Stack
```powershell
copy .env.example .env
# Set strong POSTGRES_PASSWORD, SECRET_KEY (32+ chars), and GEMINI_API_KEY
docker compose up --build
```
- Web UI & Nginx Proxy: `http://localhost:8080`
- Optional MinIO S3 & ClamAV profiles: `docker compose --profile storage --profile security up --build`

### Demo Credentials (Seeded Synthetic Org: `Pacific Horizon Logistics (Demo)`)
All demo accounts use password **`DemoPassword123!`**:

| Persona | Email | Role | Capabilities |
|---|---|---|---|
| **Business Owner / Admin** | `admin@cargoflow.demo` | `admin` | Full org admin, automation policies, user management, approvals |
| **Operations Manager** | `ops.manager@cargoflow.demo` | `ops_manager` | Full operations + **Approve / Reject** plans & communications |
| **Logistics Coordinator** | `coordinator@cargoflow.demo` | `coordinator` | Shipments, document uploads, agent workflows, corrective actions |
| **Importer / Exporter** | `importer@cargoflow.demo` | `customer` | Read-only visibility + document upload |

---

## 7. One-Click Dubai Logistics Demo (`CF-DXB-2026-001`)

CargoFlow AI includes an isolated, repeatable demonstration scenario tailored for the **Dubai AI Agents Championship**:

- **Shipment:** `CF-DXB-2026-001` (`Shanghai, China` → `Jebel Ali Port, Dubai, UAE`)
- **Cargo:** `Industrial precision valves`
- **Documents:** Commercial Invoice (`500 units`) vs. Packing List (`450 units`) & Bill of Lading (`450 units`)
- **ETA Change:** `28 November 2026` → `30 November 2026` (simulated carrier berth congestion)

### Judge Walkthrough
1. Sign in at `http://localhost:5173` and click **Reset / Seed Dubai Demo** on the **Operations Dashboard** (resets only `CF-DXB-2026-001`, preserving all other data).
2. Click **Open Demo Exception** to inspect the `50-unit` quantity discrepancy and supporting evidence.
3. Click **Investigate & Plan** (`POST /api/v1/exceptions/{id}/coordinate`) to watch `InvestigationAgent` and `ResolutionPlanningAgent` collaborate and stop at `PLAN_PENDING_APPROVAL`.
4. Switch to `ops.manager@cargoflow.demo` → **Approvals** → **Approve** the Resolution Plan.
5. Return to the exception → click **Execute Action (Simulated)** (`POST /api/v1/actions/{id}/execute`) → click **Verify Resolution** to observe the **negative verification gate** rejecting closure (`verified: false`, `criteria_failed` populated).
6. On the Dashboard, click **Submit Corrected 450-Unit Invoice** (uploads the amended 450-unit Commercial Invoice + supplier confirmation) → return to the exception → click **Verify Resolution** → all criteria pass and the exception transitions to **RESOLVED**.
7. Inspect **AI Agent Activity** (expand **Execution I/O & Evidence Trace**) and **Audit Logs** to review the complete, immutable trace.

---

## 8. Database Schema & Migrations

Alembic migrations in `backend/alembic/versions/` (`0001`–`0011`):
- `0001`–`0006`: Organizations, Users, RevokedTokens, AuditEvents, Shipments, ShipmentEvents, Documents, ExtractedFields, ShipmentExceptions, Workflows, AgentRuns, Investigations, ResolutionPlans, CorrectiveActions, CommunicationDrafts, Approvals.
- `0007_jobs_and_malware_scan`: `background_jobs` queue + `documents` malware scan columns.
- `0008_notifications`: `notifications` table for org/role/user operational alerts.
- `0009_integrations_and_webhooks`: `integration_endpoints` & `webhook_events` tables.
- `0010_enterprise_policies`: `automation_policies` table for configurable org tolerances & SLA targets.
- `0011_action_execution`: `corrective_actions` execution tracking (`assigned_agent`, `execution_status`, `approval_reference`, `input_evidence`, `output_evidence`, `is_simulated`, `executed_at`, `error_details`).

---

## 9. Automated Testing & Quality Gates

**Backend Pytest Suite (49 tests across 17 test files):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
# Observed: 49 passed, 2 warnings in 64.36s
```

**Frontend TypeScript, Production Build & Playwright Chromium E2E:**
```powershell
cd frontend
npm run typecheck    # 0 errors
npm run build        # ✓ 1671 modules transformed
npm run test:e2e     # 3 passed (21.6s) covering Scenarios 1-10
```

---

## 10. API Reference (`/api/v1`)

| Domain | Key Endpoints |
|---|---|
| **Health & Observability** | `GET /health`, `GET /ready`, `GET /metrics` |
| **Auth & Enterprise SSO** | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `GET /auth/sso/config`, `POST /auth/sso/exchange` |
| **Dashboard & Analytics** | `GET /dashboard/summary`, `GET /dashboard/activity`, `GET /dashboard/analytics` |
| **Notifications** | `GET /notifications`, `GET /notifications/unread-count`, `POST /notifications/{id}/read`, `POST /notifications/read-all` |
| **Shipments** | `POST /shipments`, `GET /shipments`, `GET /shipments/{id}`, `PATCH /shipments/{id}`, `GET /shipments/{id}/timeline`, `POST /shipments/{id}/events` |
| **Documents** | `POST /shipments/{id}/documents`, `GET /shipments/{id}/documents`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/download`, `DELETE /documents/{id}`, `PATCH /documents/{id}/fields/{field_id}` |
| **Validation & Exceptions** | `POST /shipments/{id}/validate`, `POST /shipments/{id}/monitor`, `GET /exceptions`, `GET /exceptions/{id}`, `POST /exceptions`, `PATCH /exceptions/{id}` |
| **Agents & Workflows** | `POST /workflows/discrepancy`, `POST /workflows/{id}/run`, `GET /workflows`, `GET /agents/runs`, `POST /exceptions/{id}/coordinate` |
| **Resolution, Approvals & Actions** | `POST /exceptions/{id}/investigate`, `POST /exceptions/{id}/resolution-plan`, `POST /exceptions/{id}/communications/draft`, `POST /communications/{id}/send`, `GET /approvals`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject`, `GET /actions`, `POST /actions/{id}/execute`, `POST /actions/{id}/evidence`, `POST /exceptions/{id}/verify`, `GET /audit-events` |
| **Background Jobs** | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/retry`, `GET /jobs/worker-health` |
| **Integrations & Webhooks** | `GET/POST /integrations/endpoints`, `PATCH /integrations/endpoints/{id}`, `GET /integrations/webhook-events`, `POST /integrations/webhooks/{id}`, `POST /integrations/sync-carrier/{shipment_id}` |
| **Enterprise Admin & Policies** | `GET/PATCH /enterprise/organization`, `GET/POST/PATCH /enterprise/users`, `GET/PUT /enterprise/policy`, `GET /enterprise/analytics` |
| **Hackathon Demo** | `GET /demo/status`, `POST /demo/reset`, `POST /demo/submit-corrected-evidence` |

---

## 11. Documentation Index

- [Hackathon Excellence Implementation Report](docs/HACKATHON_EXCELLENCE_REPORT.md)
- [Hackathon Demo Guide](docs/HACKATHON_DEMO_GUIDE.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Product Requirements Document (PRD)](docs/PRD.md)
- [Design Requirements Document (DRD)](docs/DRD.md)
- [Security Controls Review](docs/SECURITY.md)
- [Deployment Runbook](docs/DEPLOYMENT.md)
- [Environment Variables Reference](docs/ENVIRONMENT_VARIABLES.md)
- [Database Migrations & Backup](docs/DATABASE_MIGRATIONS.md)
- [Background Worker Operations](docs/WORKER_OPERATIONS.md)
- [Object Storage Guide](docs/OBJECT_STORAGE.md)
- [Testing & Playwright E2E Guide](docs/TESTING.md)

---

## 12. Honest Operational Boundaries

- **Simulated External Operations:** Carrier milestone sync (`SimulatedCarrierAdapter`), corrective action execution (`is_simulated=True`), and local email outbox (`EMAIL_PROVIDER=local`) are simulated until live carrier EDI/API credentials and SMTP settings are configured.
- **Financial Impact Reporting:** CargoFlow AI reports `null` / `Insufficient invoice value data` rather than inventing estimated dollar losses or savings when verified currency totals are not present in extracted documents.
- **Cloud AI & Staging Containers:** Live Google Gemini calls require `GEMINI_API_KEY`; live multi-container verification (`docker compose up --build`) requires a Docker host with PostgreSQL 16, Redis 7, and ClamAV.
