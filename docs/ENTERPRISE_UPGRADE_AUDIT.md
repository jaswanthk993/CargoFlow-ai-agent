# CargoFlow AI Enterprise — Phase 1 Repository Audit & Technical Debt

**Baseline Commit:** `05b71d5` (`main`)  
**Audit Date:** 2026-12-08  
**Repository:** https://github.com/jaswanthk993/CargoFlow-ai-agent

---

## 1. Existing Features Verified at Baseline (`05b71d5`)
- **7-Agent Architecture:** `DocumentIntelligenceAgent`, `ValidationAgent`, `MonitoringAgent`, `InvestigationAgent`, `ResolutionPlanningAgent`, `CommunicationAgent`, `VerificationAgent` orchestrated by `AgentOrchestrator` with `ToolRegistry` allowlists.
- **Database & Migrations:** SQLAlchemy 2.0 + Alembic (`0001`–`0011`), PostgreSQL-compatible with local SQLite dev/test support.
- **Document Processing:** PDF, scanned PDF (`rapidocr-onnxruntime`), DOCX, XLSX, CSV, PNG/JPEG with page/snippet provenance, SHA-256 checksums, magic-byte/zip-bomb/page-limit guards, and ClamAV `zINSTREAM` scanner.
- **Governance & Security:** Argon2 password hashing, JWT with `jti` revocation, Redis/memory rate limiting, `organization_id` tenant isolation, RBAC (`admin`, `ops_manager`, `coordinator`, `customer`), human approval gates, and evidence-gated verification.
- **Dubai Demo & Integrations:** `CF-DXB-2026-001` one-click demo (`/api/v1/demo/*`), HMAC-SHA256 webhooks, `SimulatedCarrierAdapter`, SMTP/local email delivery, OIDC SSO config, notifications, and `AutomationPolicy`.

---

## 2. Missing Features & Technical Debt Identified
1. **Enterprise UX & Design System (Phase 2):**
   - Sidebar in `AppShell.tsx` is fixed-width (`w-64`) with no collapse toggle or mobile drawer.
   - No global search bar, breadcrumb trail, or route-level `React.lazy` code splitting.
2. **Executive Control Tower & Global Shipment Management (Phase 3):**
   - `Shipment` lacks enterprise freight metadata (`container_numbers`, `vessel_name`, `voyage_number`, `commodity_description`, `hs_code_candidates`, `total_quantity`, `gross_weight_kg`, `commercial_value`, `currency`, `incoterms`, `country_of_origin`, `is_archived`).
   - `ShipmentsPage` lacks sorting, saved filter presets, and archived shipment filtering.
   - Dashboard lacks CSV export (`GET /api/v1/dashboard/export.csv`) and printable report action.
3. **Document Comparison & UAE Customs Intelligence (Phase 4):**
   - No UAE Customs & Trade Intelligence data module (HS/GCC 12-digit tariff register, UAE restricted/prohibited compliance rules, UN Comtrade Public API v1 sync + offline cache).
   - No `CustomsIntelligenceAgent` or `UAETradeIntelligencePage` / `HSCodeExplorerPage` / `CustomsCompliancePage`.
   - `ShipmentDocumentsSection` lacks a cross-document inventory/comparison summary table.
4. **Agent Operations & Risk-Scored Exception Management (Phase 5):**
   - `ShipmentException` lacks explainable `risk_score`, `risk_factors`, `assigned_to`, and `sla_due_at`.
5. **Verification & Tamper-Evident Audit Chain (Phase 6):**
   - `AuditEvent` lacks SHA-256 `previous_hash` + `event_hash` chaining and integrity verification (`GET /api/v1/audit-events/verify-integrity`).
6. **Enterprise Integrations & Expanded RBAC (Phase 7):**
   - `IntegrationEndpoint` lacks live/sandbox connection testing (`POST /api/v1/integrations/endpoints/{id}/test` + `last_test_status`).
   - `UserRole` lacks `super_admin`, `customs_specialist`, and read-only `auditor` roles.
7. **CI/CD Environment Fixes (observed on GitHub Actions):**
   - `tests/test_local_ai_and_ocr.py` needs `DejaVuSans` / `ImageFont.load_default(size=26)` fallback for Linux OCR rendering.
   - `.github/workflows/ci.yml` needs `ubuntu-24.04` and `frontend/playwright.config.ts` needs system `python` fallback when `.venv` is absent.

---

## 3. Execution Plan (One Phase at a Time)
We will implement, test, verify, and push **one phase at a time**, waiting for confirmation before starting the next phase:
- **Phase 1 (Current):** Repository audit (`docs/ENTERPRISE_UPGRADE_AUDIT.md`) + baseline verification.
- **Phase 2:** Enterprise UX & design system (collapsible sidebar, mobile drawer, global search, breadcrumbs, `React.lazy` code splitting).
- **Phase 3:** Executive control tower (CSV/print export) & global shipment management (freight metadata, sorting, archiving, presets).
- **Phase 4:** UAE Customs & Trade Intelligence module, `CustomsIntelligenceAgent`, UN Comtrade sync, and React pages.
- **Phase 5:** Exception risk scoring (`risk_score`, `risk_factors`, `sla_due_at`).
- **Phase 6:** Tamper-evident SHA-256 audit hash chain & verification UI.
- **Phase 7:** Integration connection testing & expanded RBAC roles (`super_admin`, `customs_specialist`, `auditor`).
- **Phase 8:** Linux CI fixes, full test suite, and final documentation.
