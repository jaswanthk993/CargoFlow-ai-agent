# CargoFlow AI — Testing Guide

## 1. Backend Regression & Unit/API Suite (Pytest)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

Covers:
- Auth, RBAC, Alembic SQLite `upgrade head` / `downgrade base`, PostgreSQL engine pooling & offline PostgreSQL DDL (`test_auth_and_health.py`, `test_deployment_and_postgres_config.py`)
- Multi-format extraction, RapidOCR on PNG & scanned PDFs, local/Ollama/OpenAI/Gemini provider adapters & retry/rate-limit/error tests (`test_documents_and_extraction.py`, `test_local_ai_and_ocr.py`, `test_gemini_production.py`)
- Security headers, login rate limiting (in-memory & Redis atomic sliding window / outage behavior), upload magic bytes/size/pages, ClamAV EICAR quarantine & fail-closed scanner outage, S3 & local object storage, cross-tenant isolation (`test_security_and_isolation.py`, `test_redis_rate_limit.py`, `test_object_storage.py`, `test_malware_scanning.py`)
- Deterministic validation, 7-agent orchestration, workflow idempotency, hallucinated `evidence_id` filtering, background worker retry/backoff/dead-letter, observability metrics/logging, 15-step PRD acceptance (`test_p1_workflows_and_grounding.py`, `test_worker_jobs.py`, `test_observability.py`, `test_verification_and_e2e_evals.py`)

## 2. Frontend TypeScript & Production Bundle

```powershell
cd frontend
npm run typecheck
npm run build
```

## 3. Browser End-to-End Suite (Playwright Chromium)

Playwright runs against isolated temporary SQLite storage (`127.0.0.1:18000` backend + `127.0.0.1:15173` Vite frontend) executing all 10 required scenarios end-to-end:

```powershell
cd frontend
npx playwright install chromium   # one-time setup
npm run test:e2e
```
