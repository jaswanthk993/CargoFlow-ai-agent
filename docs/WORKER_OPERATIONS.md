# CargoFlow AI — Background Worker & Queue Operations

## Architecture Overview

Heavy document OCR/extraction and long-running multi-agent tasks can execute either:
- **Inline (`WORKER_EXECUTION_MODE=inline`, default for local zero-config dev)**, or
- **Asynchronously (`WORKER_EXECUTION_MODE=async` or via explicit async endpoints / form flags)** using persistent `BackgroundJob` rows in PostgreSQL + Redis list signaling (`worker_queue_key`) consumed by `python -m app.worker`.

Supported `job_type` handlers in `backend/app/services/job_service.py`:
- `document_process`
- `discrepancy_workflow`
- `investigation`
- `resolution_plan`

## Idempotency, Retries & Dead-Letter Queue

- **Duplicate Prevention:** `enqueue_job` checks `(organization_id, idempotency_key)` for active (`queued`, `processing`) or `completed` jobs and returns the existing job instead of duplicating work.
- **Atomic Claim:** Workers execute `UPDATE background_jobs SET status='processing', attempts=attempts+1 ... WHERE id=... AND status IN ('queued','failed') AND next_run_at <= NOW()`.
- **Exponential Backoff:** Failures before `max_retries` transition to `failed` with `next_run_at = now + backoff_base * 2^(attempts - 1)`.
- **Dead Lettering:** Once `attempts >= max_retries`, jobs enter `dead_letter` status and emit `job.dead_lettered` audit events.

## Operational Endpoints & Recovery

- `GET /api/v1/jobs` (`?status=dead_letter` for inspecting permanently failed jobs)
- `GET /api/v1/jobs/{job_id}`
- `POST /api/v1/jobs/{job_id}/retry` (resets `failed`/`dead_letter` job back to `queued` safely)
- `GET /api/v1/jobs/worker-health` (heartbeat + queue counts; visible in **AI Agent Activity** UI)

### Recovering Redis or Worker Outages
1. If Redis restarts cleanly (`appendonly yes`), restart worker (`docker compose restart worker`). Any jobs persisted in PostgreSQL with `queued`/`failed` status whose Redis notification was lost are automatically claimed via the worker's DB fallback poll.
2. To inspect and retry dead-letter jobs after fixing an external failure (e.g., temporary AI provider outage), use the **Retry Job** button on the **AI Agent Activity** page or call `POST /api/v1/jobs/{job_id}/retry`.
