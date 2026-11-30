# CargoFlow AI — Phase 0 Repository Inspection & Remediation Baseline

**Generated:** 2026-11-30  
**Scope:** Full-stack baseline prior to Phase 1–12 production hardening, deployment packaging, Redis rate limiting, S3 object storage, background worker architecture, ClamAV malware scanning, Gemini production hardening, Playwright E2E, observability, and documentation.

---

## 1. Current Architecture Map

CargoFlow AI is structured as a modular monolith with clear separation between HTTP routers, business services, database models/migrations, AI provider adapters, authorized agent tools, persistent workflow state, and React SPA frontend:

- **Backend (`backend/app/`):**
  - **Entry & Middleware:** `main.py` (`create_app`, `SecurityHeadersMiddleware`, `CORSMiddleware`, `lifespan` SQLite dev bootstrap + `seed_demo_data`).
  - **Core:** `config.py` (`Settings` via `pydantic-settings`), `database.py` (`SQLAlchemy 2.0` engine & pooling), `security.py` (Argon2 + HS256 JWT + JTI revocation + RBAC), `rate_limit.py` (in-memory `SlidingWindowRateLimiter`), `exceptions.py`, `logging.py` (`StructuredFormatter` JSON logs + `request_id_ctx`).
  - **API (`/api/v1`):** `health.py`, `auth.py`, `dashboard.py`, `shipments.py`, `documents.py`, `exceptions.py`, `resolutions.py`, `agents.py`.
  - **ORM Models (`models/`) & Migrations (`alembic/versions/0001`–`0006`):** `Organization`, `User`, `RevokedToken`, `AuditEvent`, `Shipment`, `ShipmentEvent`, `Document`, `ExtractedField`, `ShipmentException`, `Workflow`, `AgentRun`, `Investigation`, `ResolutionPlan`, `CorrectiveAction`, `CommunicationDraft`, `Approval`.
  - **Storage (`storage/`):** `BaseStorage`, `LocalStorageBackend` (path-traversal guarded local disk storage).
  - **Services (`services/`):** `document_parser.py` (magic bytes, zip-bomb checks, PDF/DOCX/XLSX/CSV/image parsing, offline `RapidOCR`), `document_service.py`, `validation_service.py` (deterministic rules), `exception_service.py`, `resolution_service.py`, `shipment_service.py`, `audit_service.py`, `ai_provider.py` (`LocalDeterministicProvider`, `OllamaProvider`, `LocalOpenAIProvider`, `GeminiProvider`).
  - **Agents, Tools & Workflows:** 7 registered agents (`DocumentIntelligenceAgent`, `ValidationAgent`, `MonitoringAgent`, `InvestigationAgent`, `ResolutionPlanningAgent`, `CommunicationAgent`, `VerificationAgent`) coordinated via `AgentOrchestrator`, `ToolRegistry` (`logistics_tools.py`), and `workflow_engine.py`.
- **Frontend (`frontend/src/`):** React 19 + TypeScript + Vite 6 + Tailwind v4 SPA (`App.tsx`, `AuthContext.tsx`, `lib/api.ts`, 11 pages, `ShipmentDocumentsSection.tsx`).
- **Containers:** Initial `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, and `docker-compose.yml`.

---

## 2. Existing Implementation Status & Known Limitations

### Verified Existing Capabilities
- Auth, RBAC, org-scoped `404` isolation, JTI logout revocation, pre-validation IP + per-account login rate limit (`429`).
- Streaming upload size cap, extension + magic-byte + OOXML archive checks, PDF page / image pixel bounds, authenticated download.
- Deterministic validation (quantity, weight, reference, description, date variance, companion doc presence, duplicate checksums).
- 7-agent pipeline with `Workflow` state persistence, server-side `evidence_id` grounding filter, atomic SQL approvals (`409`), delay verification, and audit trail.

### Identified Production & Verification Gaps (Baseline)
1. **Docker Compose Environment Mismatch & Missing Services (`P0`):**
   - `docker-compose.yml` passes `JWT_SECRET_KEY` and `STORAGE_LOCAL_DIR`, whereas `Settings` in `backend/app/core/config.py` expects `SECRET_KEY` and `LOCAL_STORAGE_PATH`.
   - Missing `.dockerignore` files, missing Redis, Background Worker, optional MinIO/S3, and optional ClamAV services in `docker-compose.yml`, and no container `HEALTHCHECK` on `backend`/`frontend` or `/api/v1/ready` readiness probe.
   - Missing Nginx cache-control / asset caching rules and Dockerfiles' runtime polish; missing DB backup/restore runbook.
2. **In-Memory Rate Limiter Only (`P1`):**
   - `SlidingWindowRateLimiter` stores state in process memory; unsuitable for multi-worker production and does not connect to Redis or fail safely when Redis is required.
3. **Local Filesystem Storage Only (`P1`):**
   - `Settings.storage_backend` only permits `"local"`. No S3-compatible backend (`boto3`), document deletion/retention API/service helpers, or backend switching tests exist.
4. **Synchronous Document Processing & Workflows Only (`P1`):**
   - Heavy OCR/extraction and multi-agent workflows execute synchronously inside FastAPI HTTP handlers; no `background_jobs` ORM table, retry/backoff/dead-letter state, worker runner, or job status API/UI exists.
5. **No Malware Scanning Pipeline (`P1`):**
   - No ClamAV scanner abstraction, `scan_status` / quarantine tracking on `Document`, quarantine isolation, or EICAR test coverage exists.
6. **Gemini Production Hardening Gaps (`P0`):**
   - `get_ai_provider()` silently falls back from `gemini` to `LocalDeterministicProvider` if `GEMINI_API_KEY` is blank—violating production safety rules; `GeminiProvider` also lacks explicit 429 rate-limit handling, latency recording, and production-safe telemetry/metrics.
7. **No Browser Playwright E2E Suite (`P0`):**
   - `@playwright/test` and browser scenarios 1–10 do not exist yet.
8. **Observability, Metrics & Documentation Suite (`P1`/`P2`):**
   - No `/api/v1/ready` or `/api/v1/metrics` counters (provider latency, token usage, job failures, rate-limit hits), no structured workflow/agent/job correlation IDs across logs, and Phase 12 operational docs (`docs/ARCHITECTURE.md`, `DEPLOYMENT.md`, `ENVIRONMENT_VARIABLES.md`, `DATABASE_MIGRATIONS.md`, `WORKER_OPERATIONS.md`, `OBJECT_STORAGE.md`, `SECURITY.md`, `TESTING.md`, `HACKATHON_DEMO_GUIDE.md`, `FINAL_REMEDIATION_REPORT.md`) are not yet created.

---

## 3. Baseline Test & Infrastructure Check Results

Executed cleanly before modifying any files:

- **Backend Migrations (`alembic current`):** `Context impl SQLiteImpl` ran cleanly; 6 revisions present (`0001`–`0006`).
- **Backend Tests (`pytest -q`):** **`24 passed, 2 warnings in 44.90s`** (SQLite + `LocalDeterministicProvider`).
- **Frontend TypeScript (`npm run typecheck`):** Passed (`tsc -b --noEmit`).
- **Frontend Production Build (`npm run build`):** Passed (`✓ 1671 modules transformed`, `✓ built in 6.66s`).
- **Local Toolchain & Infrastructure Check:**
  - Available: `Python 3.13.14` (`backend/.venv`), `Node v26.5.0`, `npm 11.17.0`, Google Chrome, Microsoft Edge.
  - Unavailable on host: `docker`, `docker-compose`, `psql`, `redis-server`, `clamd`.
  - Missing Python libraries in `.venv`: `redis`, `boto3`.
  - Missing frontend dev dependencies: `@playwright/test`.

---

## 4. Planned File Changes & Execution Plan

### Files to Add or Update Across Phases 1–12
- **Infra & Packaging:** `.env.example` (root), `backend/.env.example`, `backend/.dockerignore`, `frontend/.dockerignore`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf`, `docker-compose.yml`, `backend/requirements.txt`.
- **Database & Models:** `backend/alembic/versions/0007_jobs_and_malware_scan.py`, `backend/app/models/job.py`, `backend/app/models/document.py`, `backend/app/models/__init__.py`.
- **Core, Security & Observability:** `backend/app/core/config.py`, `backend/app/core/logging.py`, `backend/app/core/metrics.py`, `backend/app/core/rate_limit.py`, `backend/app/api/v1/health.py`, `backend/app/api/v1/auth.py`, `backend/app/main.py`.
- **Storage, Malware & Worker:** `backend/app/storage/s3_storage.py`, `backend/app/storage/local_storage.py`, `backend/app/services/malware_scanner.py`, `backend/app/services/job_service.py`, `backend/app/services/document_service.py`, `backend/app/api/v1/jobs.py`, `backend/app/api/v1/documents.py`, `backend/app/api/v1/agents.py`, `backend/app/api/v1/router.py`, `backend/app/worker.py`.
- **AI & Agents:** `backend/app/services/ai_provider.py`, `backend/app/agents/base_agent.py`, `backend/app/agents/orchestrator.py`.
- **Frontend:** `frontend/package.json`, `frontend/playwright.config.ts`, `frontend/e2e/*.spec.ts`, `frontend/src/lib/api.ts`, `frontend/src/types/*.ts`, `frontend/src/components/documents/ShipmentDocumentsSection.tsx`, `frontend/src/pages/DocumentsPage.tsx`, `frontend/src/pages/ShipmentDetailPage.tsx`, `frontend/src/pages/AgentActivityPage.tsx`.
- **Docs & Tests:** `README.md`, `docs/*.md`, `backend/tests/test_redis_rate_limit.py`, `backend/tests/test_object_storage.py`, `backend/tests/test_worker_jobs.py`, `backend/tests/test_malware_scanning.py`, `backend/tests/test_gemini_production.py`, `backend/tests/test_observability.py`.

### Milestone Order
1. **Milestone 1 (Phase 1):** Dockerfiles, Nginx, `.dockerignore`, root + backend `.env.example`, Compose (Postgres 16, Redis, Worker, optional MinIO/ClamAV), `/health` & `/ready`.
2. **Milestone 2 (Phase 6):** Gemini production AI hardening (explicit config, no silent fallback in prod, 429/timeout handling, latency/token metrics, agent reliability tests).
3. **Milestone 3 (Phase 2):** Redis-backed sliding-window rate limiter abstraction + fail-closed prod option + concurrency/expiration tests.
4. **Milestone 4 (Phase 3):** S3-compatible object storage backend + retention/delete + integration tests.
5. **Milestone 5 (Phase 4 & 5):** Alembic migration `0007`, ClamAV malware scanner + quarantine + EICAR tests, persistent `BackgroundJob` + Redis worker runner (`python -m app.worker`), job APIs + UI status badges.
6. **Milestone 6 (Phase 7):** Playwright TypeScript E2E setup + all 10 required browser scenarios run against live local servers.
7. **Milestone 7 (Phases 8–12):** Observability metrics/correlation IDs, hackathon demo mode hardening, full regression + security audit, complete `docs/` suite and final deliverables.
