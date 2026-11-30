# CargoFlow AI — Deployment Runbook

## 1. Local Zero-Dependency Development (SQLite)

1. Backend:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   copy .env.example .env
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
   ```
   In `APP_ENV=development` with SQLite, FastAPI initializes tables and seeds demo data automatically on startup.
2. Frontend:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
   Access UI at `http://localhost:5173`.

## 2. Production-Like Docker Compose Deployment (PostgreSQL 16 + Redis + Worker)

### Prerequisites
- Docker Engine & Docker Compose plugin.
- Valid `GEMINI_API_KEY` (required when `AI_PROVIDER=gemini` in `APP_ENV=production`).

### Startup
1. Copy root `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set strong non-placeholder values in `.env`:
   - `POSTGRES_PASSWORD`
   - `SECRET_KEY` (32+ random chars)
   - `GEMINI_API_KEY`
   - `DEMO_MODE=false`, `VITE_ENABLE_DEMO_LOGIN=false`
3. Start core stack (`postgres`, `redis`, `backend`, `worker`, `frontend`):
   ```bash
   docker compose up --build -d
   ```
4. Enable optional S3-compatible MinIO storage and ClamAV scanning profiles:
   ```bash
   docker compose --profile storage --profile security up --build -d
   ```
5. Verify health and readiness:
   ```bash
   curl -f http://localhost:8000/api/v1/health
   curl -f http://localhost:8000/api/v1/ready
   ```
   Open UI via Nginx at `http://localhost:8080`.

### Graceful Shutdown
```bash
docker compose down
```
Both `backend` and `worker` handle `SIGTERM` cleanly.

### Secret Rotation
1. Rotate `SECRET_KEY` in `.env` (existing JWTs immediately become invalid; users re-authenticate).
2. Rotate `GEMINI_API_KEY` or `S3_SECRET_ACCESS_KEY` / `POSTGRES_PASSWORD`.
3. Recreate containers with updated environment:
   ```bash
   docker compose up -d --force-recreate backend worker
   ```
