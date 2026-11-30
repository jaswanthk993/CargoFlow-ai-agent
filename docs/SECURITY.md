# CargoFlow AI — Security Architecture & Controls Review

> **Scope Note:** This document summarizes verified codebase security controls and automated test evidence. No external authorized penetration test has been performed.

## Implemented Controls & Verification Matrix

| Control Area | Implementation | Verification Evidence |
|---|---|---|
| **Authentication & Passwords** | Argon2 hashing (`pwdlib`), HS256 JWT (`sub`, `org_id`, `role`, `jti`, `iat`, `exp`), JTI DB blocklist on logout (`RevokedToken`). | `test_login_me_and_logout_revocation`, `test_inactive_user_rejected` |
| **Authorization & Tenant Isolation** | `require_roles(...)` RBAC guards; every query filters by `current_user.organization_id` returning `404` across tenants. | `test_rbac_enforcement`, `test_cross_tenant_isolation_across_all_resources` |
| **Rate Limiting** | Pre-validation FastAPI dependency (`_enforce_login_rate_limit`) + per-account sliding window; Redis Lua atomic ZSET in multi-worker prod with fail-closed `503`. | `test_security_headers_and_login_rate_limit`, `test_redis_rate_limiter_enforces_limit_and_window_expiration`, `test_redis_outage_fails_closed_by_default_and_supports_dev_fallback` |
| **Upload Hardening & Malware Scanning** | Streaming 64 KB bounded reads (`413`), magic-byte signatures, OOXML archive decompression bomb limit (`100 MB`), PDF page cap (`25`), image pixel cap (`25M`), filename sanitization, optional fail-closed ClamAV `INSTREAM` quarantine (`422`), quarantined download/process blocks. | `test_upload_magic_bytes_stream_size_and_pdf_page_limits`, `test_clamav_clean_and_eicar_quarantine_and_unscanned_blocks`, `test_clamav_unavailable_fails_closed` |
| **Path Traversal & SSRF Prevention** | `sanitize_storage_key` + `Path.resolve().relative_to(root)` in local storage; URLs/AI endpoints strictly configured via environment (`Settings`), never user-controlled. | `test_local_and_s3_storage_backends_and_traversal_guards` |
| **SQL Injection** | Parameterized SQLAlchemy 2.0 ORM expressions throughout; atomic SQL conditional `UPDATE` for approval gating (`409`). | `test_investigation_plan_comms_approval_and_actions`, `test_p1_workflows_and_grounding` |
| **XSS & Headers** | React automatic JSX escaping; `SecurityHeadersMiddleware` & Nginx add `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store` on `/api/*`. Document downloads set `Content-Disposition: attachment`. | `test_security_headers_and_login_rate_limit`, `test_workflow_idempotency_full_state_progression_and_download` |
| **Secrets, Logs & Prod Guards** | `Settings` rejects placeholder secrets, SQLite, local mock AI, missing `GEMINI_API_KEY`, `DEMO_MODE=true`, or missing `REDIS_URL` in production; `StructuredFormatter` redacts secrets/prompts; `/docs` & OpenAPI disabled in production; non-root `cargoflow` container user. | `test_production_settings_validation_and_valid_postgres_config`, `test_structured_logging_correlation_ids_and_redaction` |
| **Prompt Injection & Grounding** | Untrusted document text fenced in `<UNTRUSTED_DOCUMENT_CONTENT>`; server-side `evidence_id` filter prevents hallucinated confirmed facts; deterministic Python math for validation; human approvals mandatory. | `test_labeled_agent_evaluation_scenarios`, `test_llm_hallucinated_evidence_id_filtered_and_retry_recovery` |
