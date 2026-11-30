# CargoFlow AI — Hackathon Demonstration Guide

## Overview
This 10-step walkthrough demonstrates autonomous multi-agent logistics exception resolution—from document ingestion and deterministic discrepancy detection to evidence-grounded investigation, human approval, verification gating, and full auditability.

> **Demo Mode Guard:** Demo accounts and quick-login helpers are restricted to `APP_ENV=development` (and `DEMO_MODE=true`), and are automatically stripped/disabled in `APP_ENV=production`.

## Quick Demo Setup

1. Ensure backend synthetic PDFs exist (`backend/demo_documents/`):
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m app.core.demo_hackathon
   ```
2. Launch local servers (`.\start_local.ps1` from repository root) and open `http://localhost:5173`.

## Judge Walkthrough Script

1. **Sign In (`coordinator@cargoflow.demo`):** Use the dev Demo Login selector or enter credentials (`DemoPassword123!`). Observe live KPI cards on **Operations Dashboard**.
2. **Open Shipment `CF-DEMO-2026-1001`:** Navigate to **Shipments** -> `CF-DEMO-2026-1001`.
3. **Upload Discrepant Documents (`backend/demo_documents/`):**
   - `01_commercial_invoice_1000.pdf` (`1,000 units`, `4,000 kg`)
   - `02_packing_list_950.pdf` (`950 units`, `3,800 kg`)
   - `03_bill_of_lading_950.pdf` (`950 units`, `3,800 kg`)
   Inspect extracted fields, page provenance, and confidence scores.
4. **Run Discrepancy Workflow:** Click **Run Discrepancy Workflow**. Deterministic Python validation detects the `50-unit (5.0%)` quantity mismatch and creates a `critical` exception.
5. **AI Investigation:** Open the quantity discrepancy exception -> click **Run Investigation Agent**. Point out separated **Confirmed Facts** (each linked to an `evidence_id`), **Hypotheses**, and **Missing Information**.
6. **Resolution Planning & Communication Draft:** Click **Generate Resolution Plan** -> optionally draft a `Customer Email`. Both require human approval before proceeding.
7. **Human Approval Gate (`ops.manager@cargoflow.demo`):** Switch to Ops Manager (or verify Coordinator cannot approve in **Approvals**) -> **Approve** the Resolution Plan to spawn tracked Corrective Actions.
8. **Corrective Action & Premature Verification Test:** Attach evidence note and mark Corrective Actions **Completed**, then click **Verify Resolution**. Observe that CargoFlow AI **blocks premature closure** because the commercial invoice discrepancy still exists.
9. **Upload Amended Invoice & Verify Resolution:** Return to shipment `CF-DEMO-2026-1001`, upload `04_commercial_invoice_corrected_950.pdf` (`950 units`), return to the exception, and click **Verify Resolution**. Verification passes and advances the exception & workflow lifecycle to **`RESOLVED`**.
10. **Traceability:** Open **AI Agent Activity** and **Audit Logs** to show every agent run, tool latency, workflow state transition, and immutable audit event.
