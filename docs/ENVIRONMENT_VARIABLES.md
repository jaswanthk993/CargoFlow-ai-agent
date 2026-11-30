# CargoFlow AI — Environment Variables Reference

All backend settings are loaded and validated by `Settings` in `backend/app/core/config.py`.

| Variable | Default | Production Requirement | Purpose |
|---|---|---|---|
| `APP_ENV` | `development` | `production` | Enables strict security checks, suppresses `/docs` & OpenAPI |
| `DATABASE_URL` | `sqlite:///./cargoflow_dev.db` | PostgreSQL DSN required | SQLAlchemy database connection URL |
| `DB_POOL_SIZE` | `10` | Tune per worker count | SQLAlchemy pool size (non-SQLite) |
| `DB_MAX_OVERFLOW` | `20` | Tune per load | SQLAlchemy overflow connections |
| `DB_POOL_RECYCLE` | `1800` | Keep <= DB idle timeout | Recycle connections in seconds |
| `SECRET_KEY` | dev placeholder | 32+ char random secret (no placeholders) | JWT signing key (HS256) |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `480` | Configure per policy | JWT token lifetime |
| `DEMO_MODE` | `false` | Must be `false` | Controls synthetic demo seeding |
| `AI_PROVIDER` | `local` | `gemini` (or `ollama`/`local_openai`) | Disallows `local`/`mock` in production |
| `AI_FALLBACK_PROVIDER` | `none` | `none`, `ollama`, or `local_openai` | Explicit fallback (never silent mock) |
| `AI_REQUEST_TIMEOUT_SECONDS` | `30.0` | Positive float | Per-request timeout for AI calls |
| `AI_MAX_RETRIES` | `3` | `>= 1` | Retry budget with exponential backoff |
| `GEMINI_API_KEY` | `""` | Required when `AI_PROVIDER=gemini` | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Any supported Gemini model | Model identifier |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | `http://127.0.0.1:11434` / `qwen2.5:7b` | Optional local LLM | Ollama endpoint and model |
| `LOCAL_AI_BASE_URL` / `LOCAL_AI_MODEL` / `LOCAL_AI_API_KEY` | `http://127.0.0.1:8080/v1` | Optional local OpenAI-compatible server | llama.cpp / LM Studio / vLLM |
| `REDIS_URL` | `""` | Required in production | Redis connection URL for rate limiting & worker |
| `RATE_LIMIT_BACKEND` | `auto` | `redis` (enforced in prod) | `auto`, `memory`, or `redis` |
| `REQUIRE_REDIS_IN_PRODUCTION` | `true` | Keep `true` | Prevents silent in-memory fallback in prod |
| `RATE_LIMIT_FAIL_CLOSED` | `true` | Keep `true` | Returns `503` if Redis limiter fails |
| `LOGIN_RATE_LIMIT_PER_MINUTE` | `20` | Adjust per policy | IP + per-account sliding window limit |
| `STORAGE_BACKEND` | `local` | `local` or `s3` | Selects storage backend |
| `LOCAL_STORAGE_PATH` | `./storage_data` | Persistent volume path | Private disk storage root |
| `S3_ENDPOINT_URL`, `S3_BUCKET_NAME`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_REGION`, `S3_USE_SSL`, `S3_KEY_PREFIX` | `""` / `us-east-1` / `documents` | Required when `STORAGE_BACKEND=s3` | S3-compatible bucket config |
| `MAX_UPLOAD_SIZE_MB` / `MAX_PDF_PAGES` / `MAX_IMAGE_PIXELS` | `25` / `25` / `25000000` | Enforce upper bounds | Upload DoS protection |
| `MALWARE_SCAN_ENABLED` | `false` | Enable with ClamAV profile | Enables ClamAV scanning before storage/OCR |
| `MALWARE_SCAN_FAIL_CLOSED` | `true` | Keep `true` | Rejects uploads (`503`) if scanner unreachable |
| `CLAMAV_HOST` / `CLAMAV_PORT` / `CLAMAV_TIMEOUT_SECONDS` | `clamav` / `3310` / `10.0` | Match ClamAV service | `clamd` TCP INSTREAM endpoint |
| `WORKER_EXECUTION_MODE` | `inline` | `async` with worker service | Controls automatic queuing vs sync dev extraction |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Explicit HTTPS origin(s) | Allowed frontend origins |
| `VITE_ENABLE_DEMO_LOGIN` (Frontend build) | `false` in Docker | Must be `false` | Hides demo quick-login UI in production |
