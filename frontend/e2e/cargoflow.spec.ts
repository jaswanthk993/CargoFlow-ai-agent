import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { expect, test } from '@playwright/test';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const venvPython =
  process.platform === 'win32'
    ? path.resolve(__dirname, '../../backend/.venv/Scripts/python.exe')
    : path.resolve(__dirname, '../../backend/.venv/bin/python');
const backendPython =
  process.env.BACKEND_PYTHON ||
  (fs.existsSync(venvPython) ? venvPython : process.platform === 'win32' ? 'python' : 'python3');

const e2eTempRoot = path.join(os.tmpdir(), 'cargoflow-playwright-e2e');
const fixturesDir = path.join(e2eTempRoot, 'fixtures');
const shipmentRef = `CF-E2E-${Date.now()}`;

async function loginViaForm(
  page: import('@playwright/test').Page,
  email: string,
  password = 'DemoPassword123!',
  expectedUrl: RegExp = /\/dashboard/
) {
  await page.goto('/login');
  await page.locator('#email').fill(email);
  await page.locator('#password').fill(password);
  await page.getByRole('button', { name: 'Sign In' }).click();
  await expect(page).toHaveURL(expectedUrl);
}

test.describe.serial('CargoFlow AI — Complete 10-Scenario End-to-End Suite', () => {
  test.beforeAll(() => {
    fs.mkdirSync(fixturesDir, { recursive: true });
    const pyScript = `
import pathlib, pymupdf
out = pathlib.Path(r"${fixturesDir.replace(/\\/g, '\\\\')}")
def make_pdf(name, lines):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "\\n".join(lines))
    doc.save(out / name)
    doc.close()
make_pdf("invoice_1000.pdf", [
    "COMMERCIAL INVOICE",
    "Invoice Number: INV-E2E-1000",
    "Shipment Reference: ${shipmentRef}",
    "Product: Precision Valves",
    "Total Quantity: 1,000 units",
    "Gross Weight: 4,000 kg",
    "Date: 2026-11-18",
])
make_pdf("packing_list_950.pdf", [
    "PACKING LIST",
    "Shipment Reference: ${shipmentRef}",
    "Product: Precision Valves",
    "Total Quantity: 950 units",
    "Gross Weight: 3,800 kg",
    "Date: 2026-11-18",
])
make_pdf("bill_of_lading_950.pdf", [
    "BILL OF LADING",
    "B/L Number: BL-E2E-950",
    "Shipment Reference: ${shipmentRef}",
    "Description: Precision Valves",
    "Total Quantity: 950 units",
    "Gross Weight: 3,800 kg",
    "Date: 2026-11-19",
])
make_pdf("invoice_corrected_950.pdf", [
    "COMMERCIAL INVOICE",
    "Invoice Number: INV-E2E-1000-REV1",
    "Shipment Reference: ${shipmentRef}",
    "Product: Precision Valves",
    "Total Quantity: 950 units",
    "Gross Weight: 3,800 kg",
    "Date: 2026-11-20",
])
`;
    execFileSync(backendPython, ['-c', pyScript], { stdio: 'inherit' });
  });

  test.afterAll(() => {
    try {
      fs.rmSync(fixturesDir, { recursive: true, force: true });
    } catch {
      // ignore cleanup errors on Windows file locks
    }
  });

  let createdShipmentUrl = '';
  let createdExceptionUrl = '';
  let pendingPlanApprovalId = '';

  test('Scenario 1: Authentication, Dashboard, Logout & Expired Session Handling', async ({ page }) => {
    await loginViaForm(page, 'coordinator@cargoflow.demo');

    await expect(page.getByText('Total Shipments')).toBeVisible();
    await expect(page.getByText('Operations Dashboard')).toBeVisible();

    // Expired/tampered token triggers 401 handler -> clears token and redirects to /login
    await page.evaluate(() => localStorage.setItem('cargoflow_access_token', 'expired.jwt.token'));
    await page.goto('/shipments');
    await expect(page).toHaveURL(/\/login/);

    // Re-login restores the original /shipments destination, then sign out cleanly
    await loginViaForm(page, 'coordinator@cargoflow.demo', 'DemoPassword123!', /\/shipments/);
    await page.getByRole('button', { name: 'Sign out' }).click();
    await expect(page).toHaveURL(/\/login/);
  });

  test('Scenarios 2-6: Shipment Creation, Document Upload, 50-Unit Discrepancy, Investigation & Planning (Coordinator)', async ({
    page,
  }) => {
    await loginViaForm(page, 'coordinator@cargoflow.demo');

    // Scenario 2: Create shipment
    await page.getByRole('link', { name: 'Shipments', exact: true }).click();
    await expect(page).toHaveURL(/\/shipments/);
    await page.getByRole('button', { name: 'New Shipment' }).click();

    await page.getByPlaceholder('CF-2026-2001').fill(shipmentRef);
    await page.getByPlaceholder('PO-ACME-1204').fill('PO-E2E-777');
    await page.getByPlaceholder('Maersk / Carrier Name').fill('Horizon E2E Line');
    await page.getByPlaceholder('Shanghai, CN').fill('Shanghai, CN');
    await page.getByPlaceholder('Los Angeles, US').fill('Dubai Jebel Ali, AE');
    await page.getByRole('button', { name: 'Create Shipment' }).click();

    await page.getByRole('link', { name: shipmentRef }).click();
    await expect(page).toHaveURL(/\/shipments\/.+/);
    createdShipmentUrl = page.url();
    await expect(page.getByText('Dubai Jebel Ali, AE', { exact: true })).toBeVisible();
    await expect(page.getByText('Pacific Horizon Logistics (Demo)').first()).toBeVisible();

    // Scenario 3: Upload Invoice (1,000), Packing List (950), Bill of Lading (950)
    const fileInput = page.locator('input[type="file"]');
    const uploadBtn = page.getByRole('button', { name: 'Upload & Extract' });

    await fileInput.setInputFiles(path.join(fixturesDir, 'invoice_1000.pdf'));
    await uploadBtn.click();
    await expect(page.getByText('invoice_1000.pdf').first()).toBeVisible();
    await expect(page.getByText('1,000 units').first()).toBeVisible();

    await fileInput.setInputFiles(path.join(fixturesDir, 'packing_list_950.pdf'));
    await uploadBtn.click();
    await expect(page.getByText('packing_list_950.pdf').first()).toBeVisible();

    await fileInput.setInputFiles(path.join(fixturesDir, 'bill_of_lading_950.pdf'));
    await uploadBtn.click();
    await expect(page.getByText('bill_of_lading_950.pdf').first()).toBeVisible();

    // Scenario 4: Run Discrepancy Workflow & verify 50-unit discrepancy
    await page.getByRole('button', { name: 'Run Discrepancy Workflow' }).click();
    await expect(page.getByText(/Workflow state:/i)).toBeVisible();

    const qtyExcLink = page.getByRole('link', { name: /quantity discrepancy \(50 unit difference\)/i }).first();
    await expect(qtyExcLink).toBeVisible();
    await qtyExcLink.click();
    await expect(page).toHaveURL(/\/exceptions\/.+/);
    createdExceptionUrl = page.url();

    await expect(page.getByText(/50\.0? units?|5\.0% variance|50 unit difference/i).first()).toBeVisible();
    await expect(page.getByText(/Evidence Citations/i)).toBeVisible();

    // Scenario 5: Run Investigation Agent -> Confirmed Facts vs Hypotheses
    await page.getByRole('button', { name: 'Run Investigation Agent' }).click();
    await expect(page.getByText('Confirmed Facts')).toBeVisible();
    await expect(page.getByText('Hypotheses')).toBeVisible();
    await expect(page.getByText(/reports total_quantity =/i).first()).toBeVisible();

    // Scenario 6: Generate Resolution Plan + verify Coordinator cannot approve
    await page.getByRole('button', { name: 'Generate Resolution Plan' }).click();
    await expect(page.getByText('Plan v1')).toBeVisible();
    await expect(page.getByText('pending').first()).toBeVisible();

    await page.getByRole('link', { name: 'Approvals', exact: true }).click();
    await expect(page).toHaveURL(/\/approvals/);
    await expect(page.getByRole('button', { name: 'Approve' })).toHaveCount(0);

    // Verify backend also enforces 403 for coordinator approval & capture approval ID
    const coordResult = await page.evaluate(async () => {
      const token = localStorage.getItem('cargoflow_access_token');
      const listResp = await fetch('/api/v1/approvals?status=pending', {
        headers: { Authorization: `Bearer ${token}` },
      });
      const approvals = await listResp.json();
      const planApproval = approvals.find((a: { action_type: string }) => a.action_type === 'resolution_plan');
      const forbidResp = await fetch(`/api/v1/approvals/${planApproval.id}/approve`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      return { status: forbidResp.status, id: planApproval.id };
    });
    expect(coordResult.status).toBe(403);
    pendingPlanApprovalId = coordResult.id;

    await page.getByRole('button', { name: 'Sign out' }).click();
  });

  test('Scenarios 7-10: Ops Manager Approval, Duplicate Lockout, Corrective Action, Verification Gate & Audit Trail', async ({
    page,
  }) => {
    await loginViaForm(page, 'ops.manager@cargoflow.demo');

    // Scenario 7: Approve plan in Approval Center + duplicate approval returns 409
    await page.getByRole('link', { name: 'Approvals', exact: true }).click();
    await expect(page.getByText('Approve Resolution Plan')).toBeVisible();
    await page.getByRole('button', { name: 'Approve' }).first().click();
    await expect(page.getByText('No pending approval requests found.')).toBeVisible();

    const dupStatus = await page.evaluate(async (appId) => {
      const token = localStorage.getItem('cargoflow_access_token');
      const r = await fetch(`/api/v1/approvals/${appId}/approve`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      return r.status;
    }, pendingPlanApprovalId);
    expect(dupStatus).toBe(409);

    // Scenario 8: Attach evidence and mark all corrective actions completed
    await page.goto(createdExceptionUrl);
    const evidenceInputs = page.getByPlaceholder('Attach completion evidence note...');
    await expect(evidenceInputs.first()).toBeVisible();
    const count = await evidenceInputs.count();
    expect(count).toBeGreaterThan(0);

    for (let i = 0; i < count; i++) {
      await evidenceInputs.nth(i).fill('Supplier confirmed corrected batch count at 950 units.');
      const evRespPromise = page.waitForResponse(
        (resp) => resp.url().includes('/evidence') && resp.request().method() === 'POST'
      );
      await page.getByRole('button', { name: 'Attach Evidence' }).nth(i).click();
      await evRespPromise;
    }

    const completeBtns = page.getByRole('button', { name: 'Mark Completed' });
    let remaining = await completeBtns.count();
    while (remaining > 0) {
      await completeBtns.first().click();
      await expect(completeBtns).toHaveCount(remaining - 1);
      remaining -= 1;
    }

    // Scenario 9a: Premature verification MUST be blocked
    await page.getByRole('button', { name: 'Verify Resolution' }).click();
    await expect(page.getByText(/Verification Failed — Exception Kept Open/i)).toBeVisible();

    // Scenario 9b: Upload corrected 950-unit commercial invoice, then verify resolution passes
    await page.goto(createdShipmentUrl);
    await page.locator('input[type="file"]').setInputFiles(path.join(fixturesDir, 'invoice_corrected_950.pdf'));
    await page.getByRole('button', { name: 'Upload & Extract' }).click();
    await expect(page.getByText('invoice_corrected_950.pdf').first()).toBeVisible();

    await page.goto(createdExceptionUrl);
    await page.getByRole('button', { name: 'Verify Resolution' }).click();
    await expect(page.getByText(/Verification Passed — Exception Resolved/i)).toBeVisible();
    await expect(page.getByText('RESOLVED').first()).toBeVisible();

    // Scenario 10: Inspect AI Agent Activity & Audit Logs
    await page.getByRole('link', { name: 'AI Agent Activity', exact: true }).click();
    await expect(page.getByText('investigation_agent').first()).toBeVisible();
    await expect(page.getByText('verification_agent').first()).toBeVisible();
    await expect(page.getByText('RESOLVED').first()).toBeVisible();
    await expect(page.getByText('Background Worker Queue & Retries')).toBeVisible();

    await page.getByRole('link', { name: 'Audit Logs', exact: true }).click();
    await expect(page.getByText('verification.passed').first()).toBeVisible();
    await expect(page.getByText('shipment.created').first()).toBeVisible();
  });
});
