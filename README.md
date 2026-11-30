# CargoFlow AI

**Autonomous Logistics Exception Investigation, Coordination & Verification Platform**

> **Core Principle:** *An exception is not resolved because an AI agent says it is resolved. It is resolved only when updated evidence satisfies the verification criteria.*

---

## 1. Why CargoFlow AI Matters

International freight forwarding and import/export operations fail most often in the **gap between knowing something is wrong and actually resolving it**:

- A supplier's **Commercial Invoice** lists `1,000 units`, while the warehouse **Packing List** and carrier **Bill of Lading** list `950 units`.
- A vessel encounters port congestion, shifting the **ETA by 48 hours**, yet customers and customs brokers are notified late—or with inconsistent numbers.
- Operations coordinators spend hours manually opening PDFs, spreadsheets, and email threads to cross-check quantities, weights, and shipment references, draft follow-ups, and track whether the supplier ever sent a corrected invoice.

Most logistics software stops at **visibility** (dashboards showing "Delayed" or "Alert"). Generic AI chatbots stop at **text generation** (summarizing a prompt without workflow state, permissions, or proof).

**CargoFlow AI closes that operational gap** by running a controlled, auditable, human-governed exception-resolution lifecycle:

1. **Extract with Provenance:** Reads PDF, DOCX, XLSX, CSV, and image files and records every extracted value alongside its document ID, page number, source snippet, and confidence score.
2. **Validate Deterministically:** Never trusts an LLM to do exact math. Deterministic Python rules compare quantities, weights, shipment references, product descriptions, duplicate checksums, and companion document completeness.
3. **Investigate Honestly:** Retrieves shipment context, documents, and exception history through authorized tools, explicitly separating **Confirmed Facts** (with evidence IDs), **Hypotheses** (with confidence), and **Missing Information**—without fabricating evidence.
4. **Plan & Coordinate with Human Oversight:** Generates structured corrective action plans and evidence-backed stakeholder communication drafts (customer emails, carrier follow-ups, internal escalations).
5. **Enforce Human Approval Gates:** External communications and resolution plans require explicit `ops_manager` or `admin` approval before actions are spawned or messages are marked dispatched (simulated in MVP).
6. **Verify Before Closing:** Exceptions cannot be manually forced to `resolved`. The `VerificationAgent` re-checks completed corrective actions, attached evidence, and re-runs cross-document validation against newly uploaded documents before closing the exception and workflow.
7. **Preserve a Complete Audit Trail:** Every login, upload, field edit, agent run, tool call, approval decision, and verification pass/fail is recorded immutably.

---

## 2. System Architecture

CargoFlow AI is built as a modular monolith with strict separation between API routes, deterministic business rules, AI providers, authorized tools, and persistent workflow state:

- **Backend (`backend/`):** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic (`0001`–`0006` migrations, PostgreSQL-compatible with local SQLite dev/test fallback).
- **Document Processing & Local OCR:** `PyMuPDF`, `python-docx`, `openpyxl`, `Pillow`, `csv`, and **offline `rapidocr-onnxruntime`** (local ONNX OCR weights for PNG, JPEG, and scanned PDFs) with SHA-256 checksums and private disk storage ([local_storage.py](backend/app/storage/local_storage.py)).
- **100% Local AI Layer:** Provider abstraction ([ai_provider.py](backend/app/services/ai_provider.py)) supporting:
  - `LocalDeterministicProvider` (`AI_PROVIDER=local` — zero external servers or API keys required)
  - `OllamaProvider` (`AI_PROVIDER=ollama` — local Ollama server at `http://127.0.0.1:11434`)
  - `LocalOpenAIProvider` (`AI_PROVIDER=local_openai` — local `llama.cpp` `llama-server`, LM Studio, or LocalAI)
  - Optional `GeminiProvider` (`AI_PROVIDER=gemini`) if you ever choose cloud mode.
- **Controlled Agent Orchestration:**
  - `AgentOrchestrator` ([orchestrator.py](backend/app/agents/orchestrator.py))
  - `AgentRegistry` ([registry.py](backend/app/agents/registry.py))
  - `ToolRegistry` ([base_tool.py](backend/app/tools/base_tool.py), [logistics_tools.py](backend/app/tools/logistics_tools.py))
  - Persistent `Workflow` state machine ([workflow_engine.py](backend/app/workflows/workflow_engine.py))
  - **7 Registered Agents:**
    1. `DocumentIntelligenceAgent`
    2. `ValidationAgent`
    3. `MonitoringAgent`
    4. `InvestigationAgent`
    5. `ResolutionPlanningAgent`
    6. `CommunicationAgent`
    7. `VerificationAgent`
- **Frontend (`frontend/`):** React 19, TypeScript, Vite, Tailwind CSS v4, TanStack Query, React Router.

### Authoritative Specifications & Operations Docs
- [Product Requirements Document (PRD)](docs/PRD.md)
- [Design Requirements Document (DRD)](docs/DRD.md)
- [Requirements-to-Implementation Checklist](docs/CHECKLIST.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Deployment Runbook](docs/DEPLOYMENT.md)
- [Environment Variables](docs/ENVIRONMENT_VARIABLES.md)
- [Database Migrations & Backup](docs/DATABASE_MIGRATIONS.md)
- [Background Worker Operations](docs/WORKER_OPERATIONS.md)
- [Object Storage Guide](docs/OBJECT_STORAGE.md)
- [Security Controls Review](docs/SECURITY.md)
- [Testing & Playwright E2E Guide](docs/TESTING.md)
- [Hackathon Demo Guide](docs/HACKATHON_DEMO_GUIDE.md)
- [Final Remediation Report](docs/FINAL_REMEDIATION_REPORT.md)

---

## 3. Setup & Running Locally

### Prerequisites
- **Python 3.13+**
- **Node.js 20+** and **npm**
- **Optional for staging/production:** PostgreSQL database URL and a Google Gemini API key (`GEMINI_API_KEY`).

### Quickest 1-Command Local Launch (100% Offline)
From the project root (`cargoai/`), run:
```powershell
.\start_local.ps1
```
This uses `backend/.env` (`AI_PROVIDER=local`, local SQLite DB `cargoflow_dev.db`, local private storage `backend/storage_data/`, and offline RapidOCR) and launches both servers locally (`http://localhost:5173` and `http://127.0.0.1:8000`).

### Step 1: Configure & Start the Backend Manually
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Edit `backend/.env` as needed:
- **Zero-dependency 100% local mode (default):** Keep `APP_ENV=development`, `AI_PROVIDER=local`, and `DATABASE_URL=sqlite:///./cargoflow_dev.db`. Tables, local RapidOCR, and synthetic demo data work completely offline.
- **Local LLM via Ollama (100% local):** Install Ollama, run `ollama pull qwen2.5:7b`, and set:
  ```env
  AI_PROVIDER=ollama
  OLLAMA_BASE_URL=http://127.0.0.1:11434
  OLLAMA_MODEL=qwen2.5:7b
  ```
- **Local GGUF via `llama.cpp` / LM Studio (100% local):** Place `.gguf` files in [backend/local_models/](backend/local_models/README.md), start `llama-server`, and set:
  ```env
  AI_PROVIDER=local_openai
  LOCAL_AI_BASE_URL=http://127.0.0.1:8080/v1
  LOCAL_AI_MODEL=local-model
  ```
- **Optional Docker Compose (PostgreSQL 16 + Redis + Worker + Backend + Nginx Frontend):**
  ```powershell
  copy .env.example .env
  # Edit .env and set strong POSTGRES_PASSWORD, SECRET_KEY, and GEMINI_API_KEY
  docker compose up --build
  ```
  Then open `http://localhost:8080` (`nginx` serves the SPA and proxies `/api/*` to FastAPI). Enable optional MinIO S3 storage and ClamAV scanning profiles via `docker compose --profile storage --profile security up --build`.

- **Optional PostgreSQL (Local Native):** Set `DATABASE_URL=postgresql+psycopg://postgres:postgres@localhost:5432/cargoflow`, then run:
  ```powershell
  .\.venv\Scripts\python.exe -m alembic upgrade head
  .\.venv\Scripts\python.exe -m app.core.seed
  ```

Start the API server:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`
- Health endpoint: `http://127.0.0.1:8000/api/v1/health`

### Step 2: Start the Frontend
In a separate terminal:
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`. Vite proxies `/api/*` requests directly to `http://127.0.0.1:8000`.

---

## 4. Demo Accounts & Role-Based Access Control (RBAC)

Development seeding creates one synthetic demo organization (**Pacific Horizon Logistics (Demo)**), three sample shipments (`CF-DEMO-2026-1001`, `CF-DEMO-2026-1002`, `CF-DEMO-2026-1003`), and four persona accounts (all use password `DemoPassword123!`):

| Persona | Email | Role | Permissions |
|---|---|---|---|
| **Operations Manager** | `ops.manager@cargoflow.demo` | `ops_manager` | Full operational access **+ Approve / Reject** plans & communications |
| **Logistics Coordinator** | `coordinator@cargoflow.demo` | `coordinator` | Create/edit shipments, upload/review docs, run agents, track actions (cannot approve gated actions) |
| **Importer / Exporter** | `importer@cargoflow.demo` | `customer` | View org shipments/exceptions and upload supporting documents (read-only on approvals/mutations) |
| **Business Owner / Admin** | `admin@cargoflow.demo` | `admin` | Full organizational access including approvals |

All data is strictly isolated by `organization_id`—users in one organization receive `404` if querying resources from another organization.

---

## 5. How to Use CargoFlow AI (Step-by-Step Workflows)

### End-to-End Hackathon Walkthrough (PRD Section 11 Scenario)
Pre-built synthetic PDFs for this scenario exist in `backend/demo_documents/` (regenerate anytime via `python -m app.core.demo_hackathon`):
- `01_commercial_invoice_1000.pdf` — **1,000 units**, 4,000 kg
- `02_packing_list_950.pdf` — **950 units**, 3,800 kg
- `03_bill_of_lading_950.pdf` — **950 units**, 3,800 kg
- `04_commercial_invoice_corrected_950.pdf` — **950 units**, 3,800 kg *(amended invoice)*

Follow these steps in the web UI:

1. **Sign In:** Open `http://localhost:5173` and select **Ops Manager** (`ops.manager@cargoflow.demo`) or **Coordinator** (`coordinator@cargoflow.demo`).
2. **Open a Shipment:** Go to **Shipments** and click `CF-DEMO-2026-1001` (or click **New Shipment** to create your own).
3. **Upload Shipping Documents:** In the **Shipping Documents & Extracted Fields** section, upload:
   - `01_commercial_invoice_1000.pdf`
   - `02_packing_list_950.pdf`
   - `03_bill_of_lading_950.pdf`
   Click any uploaded document to inspect extracted fields (`total_quantity`, `gross_weight_kg`, `shipment_reference`, etc.), page numbers, source snippets, and confidence scores. You can **Confirm** or **Edit** extracted fields right there.
4. **Detect the 50-Unit Discrepancy:** Click **Validate Documents** on the Shipment Detail page (or trigger `POST /api/v1/workflows/discrepancy`).
   - Deterministic Python validation detects the `1,000` vs `950` unit mismatch (`5%` / `50` units) and creates a **Critical** `quantity_mismatch` exception (plus `weight_mismatch`).
5. **Run AI Investigation:** Open the created exception from the Shipment card or the **Exceptions** tab, then click **Run Investigation Agent**.
   - Review **Confirmed Facts** (each linked to an `evidence_id`), **Hypotheses** (with confidence), and **Missing Information** (e.g., supplier confirmation / amended invoice).
6. **Generate a Resolution Plan:** Click **Generate Resolution Plan**.
   - Creates a versioned `ResolutionPlan` with responsible stakeholders, deadlines, verification criteria, and a pending approval gate.
7. **Draft Stakeholder Communication:** Under **Stakeholder Communication Drafts**, choose `Customer Email` (or `Carrier Follow-up` / `Internal Escalation`), optionally set a recipient, and click **Draft Message**.
   - You can **Edit Draft** before approval, but it remains `pending_approval` and cannot be marked sent without human approval.
8. **Approve in Approval Center:** Open **Approvals** (must be signed in as `ops_manager` or `admin`). Add optional comments and click **Approve** on:
   - The **Resolution Plan** approval → automatically creates tracked **Corrective Actions**.
   - The **External Communication** approval → marks the draft `sent_simulated` and logs the approval.
9. **Test Verification Gating (Negative Check):**
   - Return to the exception and attach evidence + click **Mark Completed** on the corrective actions *before* uploading the amended invoice.
   - Click **Verify Resolution**. CargoFlow AI **refuses to close the exception** (`verified: false`) because cross-document re-validation still finds the quantity discrepancy.
10. **Upload Corrected Evidence & Verify Resolution:**
    - Go back to the shipment and upload `04_commercial_invoice_corrected_950.pdf` (950 units, 3,800 kg).
    - Return to the exception and click **Verify Resolution**.
    - Now all corrective actions are complete with evidence AND cross-document validation passes with zero remaining discrepancies—the exception and its workflow transition to **Resolved**.
11. **Audit & Agent Observability:**
    - Check **AI Agent Activity** to inspect every `AgentRun`, authorized tool call latency, model/prompt version, and workflow state transitions.
    - Check **Audit Logs** to filter and inspect the immutable trail from `shipment.created` through `verification.passed`.

### Delay Monitoring Workflow
1. Open shipment `CF-DEMO-2026-1002` (or any shipment) and use **Record Event / Simulate Delay** to log a delay or ETA slip.
2. Click **Run Monitoring** to generate `shipment_delay` / `eta_change` exceptions backed by the timeline event evidence, then investigate, plan, draft carrier/customer updates, and verify just like document discrepancies.

---

## 6. Implemented API Overview (`/api/v1`)

| Domain | Endpoints |
|---|---|
| **Health & Observability** | `GET /health`, `GET /ready`, `GET /metrics` |
| **Auth** | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` |
| **Dashboard** | `GET /dashboard/summary`, `GET /dashboard/activity` |
| **Shipments** | `POST /shipments`, `GET /shipments`, `GET /shipments/{id}`, `PATCH /shipments/{id}`, `GET /shipments/{id}/timeline`, `POST /shipments/{id}/events` |
| **Documents** | `POST /shipments/{id}/documents`, `GET /shipments/{id}/documents`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/download`, `DELETE /documents/{id}`, `GET /documents/{id}/fields`, `POST /documents/{id}/process`, `PATCH /documents/{id}/fields/{field_id}` |
| **Validation & Exceptions** | `POST /shipments/{id}/validate`, `POST /shipments/{id}/monitor`, `GET /exceptions`, `GET /exceptions/{id}`, `POST /exceptions`, `PATCH /exceptions/{id}` |
| **Agents & Workflows** | `POST /workflows/discrepancy`, `POST /workflows/{id}/run`, `GET /workflows`, `GET /workflows/{id}`, `GET /agents/runs`, `GET /agents/runs/{id}` |
| **Background Jobs** | `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/retry`, `GET /jobs/worker-health`, `POST /jobs/workflows/discrepancy`, `POST /jobs/exceptions/{id}/investigate`, `POST /jobs/exceptions/{id}/resolution-plan` |
| **Investigation & Resolution** | `POST /exceptions/{id}/investigate`, `GET /exceptions/{id}/investigations`, `POST /exceptions/{id}/resolution-plan`, `GET /exceptions/{id}/plans`, `POST /exceptions/{id}/communications/draft`, `GET /exceptions/{id}/communications`, `PATCH /communications/{id}` |
| **Approvals, Actions, Verification & Audit** | `GET /approvals`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject`, `GET /actions`, `PATCH /actions/{id}`, `POST /actions/{id}/evidence`, `POST /exceptions/{id}/verify`, `GET /audit-events` |

---

## 7. Automated Testing

Run the full backend test and agent evaluation suite:
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Run the frontend TypeScript typecheck, Vite production build, and Playwright Chromium E2E suite:
```powershell
cd frontend
npm run typecheck
npm run build
npm run test:e2e
```

---

## 8. MVP Scope & Honest Boundaries
- **Simulated External Integrations:** Carrier milestone updates (`source="simulator"`) and stakeholder emails (`status="sent_simulated"`) are simulated in the MVP. No real emails are sent and no live carrier/customs APIs are called.
- **Storage & Database:** Local development defaults to private disk storage (`backend/storage_data/`) and SQLite if PostgreSQL is not configured. Staging and production deployments require `APP_ENV=production`, a strong 32+ character `SECRET_KEY`, `CORS_ORIGINS` without `*`, `REDIS_URL`, `GEMINI_API_KEY`, and a PostgreSQL `DATABASE_URL`.
- **Untrusted Document Handling:** Uploaded document contents are isolated inside `<UNTRUSTED_DOCUMENT_CONTENT>` delimiters, schema-validated via Pydantic, and cannot override agent instructions or grant tool permissions.
