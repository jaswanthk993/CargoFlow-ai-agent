# CargoFlow AI Backend

FastAPI + SQLAlchemy + Alembic backend for CargoFlow AI.

## Setup (Local Development)

1. Create and activate the virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Copy `.env.example` to `.env` and configure `DATABASE_URL` (PostgreSQL recommended for staging/production; SQLite fallback works in `APP_ENV=development` when no local Postgres is running).
3. Run database migrations:
   ```powershell
   alembic upgrade head
   ```
4. Optionally seed synthetic demo users:
   ```powershell
   python -m app.core.seed
   ```
5. Start the API server:
   ```powershell
   uvicorn app.main:app --reload --port 8000
   ```

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
