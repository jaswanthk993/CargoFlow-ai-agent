#!/usr/bin/env bash
# Unified local QA suite for CargoFlow AI.
# Runs backend Alembic migrations + pytest, frontend typecheck + production build + Playwright E2E
# (with HTML report), and docker-compose config validation, then writes an aggregated HTML summary.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPORT_DIR="${ROOT_DIR}/qa-report"
mkdir -p "${REPORT_DIR}"

BACKEND_PYTHON="${BACKEND_PYTHON:-}"
if [[ -z "${BACKEND_PYTHON}" ]]; then
  if [[ -x "${ROOT_DIR}/backend/.venv/bin/python" ]]; then
    BACKEND_PYTHON="${ROOT_DIR}/backend/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    BACKEND_PYTHON="python3"
  else
    BACKEND_PYTHON="python"
  fi
fi

TMPDB="$(mktemp /tmp/cargoflow-qa-runner-XXXXXX.db)"
trap 'rm -f "${TMPDB}"' EXIT

STATUS_BACKEND="PASS"
STATUS_FRONTEND_BUILD="PASS"
STATUS_PLAYWRIGHT="PASS"
STATUS_DOCKER="PASS"

echo "==> [1/4] Backend Alembic migrations & pytest"
if ! (
  cd "${ROOT_DIR}/backend"
  APP_ENV=test DATABASE_URL="sqlite:///${TMPDB}" "${BACKEND_PYTHON}" -m alembic upgrade head
  APP_ENV=test DATABASE_URL="sqlite:///${TMPDB}" "${BACKEND_PYTHON}" -m pytest -v --junitxml="${REPORT_DIR}/backend-junit.xml"
); then
  STATUS_BACKEND="FAIL"
fi

echo "==> [2/4] Frontend typecheck & Vite production build"
if ! (
  cd "${ROOT_DIR}/frontend"
  npm run typecheck && npm run build
); then
  STATUS_FRONTEND_BUILD="FAIL"
fi

echo "==> [3/4] Playwright E2E suite (HTML report -> qa-report/playwright)"
if ! (
  cd "${ROOT_DIR}/frontend"
  PLAYWRIGHT_HTML_OUTPUT_DIR="${REPORT_DIR}/playwright" \
    PLAYWRIGHT_HTML_OPEN=never \
    npx playwright test --reporter=list,html
); then
  STATUS_PLAYWRIGHT="FAIL"
fi

echo "==> [4/4] Docker Compose config validation"
if command -v docker >/dev/null 2>&1; then
  if ! (
    cd "${ROOT_DIR}"
    POSTGRES_PASSWORD=ci-postgres-password-placeholder \
      SECRET_KEY=ci-secret-key-placeholder-at-least-32-chars-long \
      docker compose config --quiet
  ); then
    STATUS_DOCKER="FAIL"
  fi
else
  STATUS_DOCKER="SKIPPED"
fi

cat > "${REPORT_DIR}/index.html" <<EOF
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>CargoFlow AI — QA Summary Report</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; margin: 2rem; color: #0f172a; background: #f8fafc; }
    .card { background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 1.5rem; max-width: 720px; }
    table { width: 100%; border-collapse: collapse; margin-top: 1rem; }
    th, td { text-align: left; padding: 0.6rem 0.75rem; border-bottom: 1px solid #e2e8f0; font-size: 0.9rem; }
    .PASS { color: #15803d; font-weight: 600; }
    .FAIL { color: #b91c1c; font-weight: 600; }
    .SKIPPED { color: #b45309; font-weight: 600; }
  </style>
</head>
<body>
  <div class="card">
    <h1>CargoFlow AI — Local QA Summary</h1>
    <p>Generated at $(date -u +"%Y-%m-%dT%H:%M:%SZ")</p>
    <table>
      <thead><tr><th>Stage</th><th>Status</th><th>Artifact</th></tr></thead>
      <tbody>
        <tr><td>Backend Alembic + Pytest</td><td class="${STATUS_BACKEND}">${STATUS_BACKEND}</td><td>backend-junit.xml</td></tr>
        <tr><td>Frontend Typecheck + Build</td><td class="${STATUS_FRONTEND_BUILD}">${STATUS_FRONTEND_BUILD}</td><td>frontend/dist/</td></tr>
        <tr><td>Playwright E2E Suite</td><td class="${STATUS_PLAYWRIGHT}">${STATUS_PLAYWRIGHT}</td><td><a href="playwright/index.html">playwright/index.html</a></td></tr>
        <tr><td>Docker Compose Validation</td><td class="${STATUS_DOCKER}">${STATUS_DOCKER}</td><td>docker-compose.yml</td></tr>
      </tbody>
    </table>
  </div>
</body>
</html>
EOF

echo "==> QA summary written to ${REPORT_DIR}/index.html"
echo "    Backend=${STATUS_BACKEND} Build=${STATUS_FRONTEND_BUILD} Playwright=${STATUS_PLAYWRIGHT} Docker=${STATUS_DOCKER}"

if [[ "${STATUS_BACKEND}" == "FAIL" || "${STATUS_FRONTEND_BUILD}" == "FAIL" || "${STATUS_PLAYWRIGHT}" == "FAIL" || "${STATUS_DOCKER}" == "FAIL" ]]; then
  exit 1
fi
