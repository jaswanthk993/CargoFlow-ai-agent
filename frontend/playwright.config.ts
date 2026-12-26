import path from 'node:path';
import os from 'node:os';
import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { defineConfig, devices } from '@playwright/test';

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const e2eTempRoot = path.join(os.tmpdir(), 'cargoflow-playwright-e2e');
fs.mkdirSync(e2eTempRoot, { recursive: true });
const e2eDbFile = path.join(e2eTempRoot, 'e2e.db');
const e2eDbPath = e2eDbFile.replace(/\\/g, '/');
const e2eStorageDir = path.join(e2eTempRoot, 'storage');

const venvPython =
  process.platform === 'win32'
    ? path.resolve(__dirname, '../backend/.venv/Scripts/python.exe')
    : path.resolve(__dirname, '../backend/.venv/bin/python');
const backendPython =
  process.env.BACKEND_PYTHON ||
  (fs.existsSync(venvPython) ? venvPython : process.platform === 'win32' ? 'python' : 'python3');

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    baseURL: 'http://127.0.0.1:15173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],
  webServer: [
    {
      command: `node -e "const fs=require('fs'); const p=process.env.E2E_DB_FILE; for (const s of ['','-wal','-shm']) fs.rmSync(p+s,{force:true});" && "${backendPython}" -m uvicorn app.main:app --host 127.0.0.1 --port 18000`,
      cwd: path.resolve(__dirname, '../backend'),
      url: 'http://127.0.0.1:18000/api/v1/health',
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        APP_ENV: 'development',
        E2E_DB_FILE: e2eDbFile,
        DATABASE_URL: `sqlite:///${e2eDbPath}`,
        LOCAL_STORAGE_PATH: e2eStorageDir,
        AI_PROVIDER: 'local',
        DEMO_MODE: 'true',
        CORS_ORIGINS: 'http://127.0.0.1:15173,http://localhost:15173',
      },
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 15173',
      cwd: __dirname,
      url: 'http://127.0.0.1:15173',
      reuseExistingServer: false,
      timeout: 60_000,
      env: {
        VITE_API_PROXY_TARGET: 'http://127.0.0.1:18000',
        VITE_ENABLE_DEMO_LOGIN: 'true',
      },
    },
  ],
});
