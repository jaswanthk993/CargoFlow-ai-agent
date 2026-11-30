# CargoFlow AI — Database Migrations, Backup & Recovery

## Alembic Migration History

Migrations reside in `backend/alembic/versions/`:
1. `0001_initial_auth_and_audit` — `organizations`, `users`, `revoked_tokens`, `audit_events`
2. `0002_shipments_and_events` — `shipments`, `shipment_events`
3. `0003_documents_and_fields` — `documents`, `extracted_fields`
4. `0004_exceptions` — `exceptions` (`ShipmentException`)
5. `0005_workflows_and_agent_runs` — `workflows`, `agent_runs`
6. `0006_investigation_resolutions` — `investigations`, `resolution_plans`, `corrective_actions`, `communication_drafts`, `approvals`
7. `0007_jobs_and_malware_scan` — `background_jobs`, plus `scan_status`, `scan_result`, `scanned_at` on `documents`

## Common Migration Commands

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic upgrade head --sql   # Offline SQL inspection
```

Inside `backend/Dockerfile`, container startup automatically applies `alembic upgrade head` before starting Uvicorn.

## PostgreSQL Backup & Restore Procedures

### Backup (Consistent Snapshot)
```bash
docker compose exec -T postgres pg_dump -U "${POSTGRES_USER:-cargoflow}" -Fc "${POSTGRES_DB:-cargoflow}" > "cargoflow_backup_$(date +%Y%m%d_%H%M%S).dump"
```
Verify non-empty dump and store encrypted backups off-host. Always co-back up object storage (`storage_data` volume or S3 bucket versioning).

### Restore
```bash
docker compose stop backend worker
docker compose exec -T postgres pg_restore -U "${POSTGRES_USER:-cargoflow}" -d "${POSTGRES_DB:-cargoflow}" --clean --if-exists < cargoflow_backup.dump
docker compose up -d backend worker
```
