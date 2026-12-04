#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

echo "======================================================================"
echo "  Ohlad Full-Stack End-to-End Verification Runner"
echo "  Suites: (1) Backend + CLI E2E  (2) Frontend Vitest  (3) Playwright"
echo "======================================================================"

echo ""
echo "[1/4] Running Backend REST, RBAC & CLI End-to-End Suite..."
source backend/venv/bin/activate
pytest backend/tests/e2e/ backend/tests/unit/core/test_selfservice_ux_contracts.py -q
BACKEND_STATUS="PASS"

echo ""
echo "[2/4] Running Frontend Vitest Unit & Component Suite..."
(cd frontend && npx vitest run)
VITEST_STATUS="PASS"

echo ""
echo "[3/4] Ensuring Docker Demo Stack is Up, Healthy & Freshly Seeded..."
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  if ! curl -fsS http://localhost:8080/api/health/live/ >/dev/null 2>&1; then
    echo "Starting Docker Compose stack..."
    docker compose up -d --build
  fi
  for i in $(seq 1 30); do
    if curl -fsS http://localhost:8080/api/health/live/ >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done
  docker compose exec -T backend python manage.py migrate --noinput
  docker compose exec -T backend python manage.py bootstrap_demo
  echo ""
  echo "[4/4] Running Playwright Real Headless Chromium E2E Journeys (Admin + Analyst)..."
  (cd frontend && npx playwright test)
  PLAYWRIGHT_STATUS="PASS"
else
  echo "ERROR: Docker daemon is not running; cannot execute live Playwright stack tests."
  exit 1
fi

echo ""
echo "======================================================================"
echo "  E2E SUITE SUMMARY"
echo "----------------------------------------------------------------------"
echo "  1. Backend REST + RBAC + CLI E2E Suite : ${BACKEND_STATUS}"
echo "  2. Frontend Vitest Component Suite     : ${VITEST_STATUS}"
echo "  3. Playwright Chromium Admin + Analyst : ${PLAYWRIGHT_STATUS}"
echo "======================================================================"
