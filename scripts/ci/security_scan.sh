#!/bin/bash
# Ohlad Security Scanning Pipeline (SAST)
set -e

cd "$(dirname "$0")/../.."

echo "---------------------------------------------------------------"
echo "STARTING OHLAD SECURITY SCANNING (SAST)"
echo "---------------------------------------------------------------"

echo "[1/2] Running Bandit (Python security checks)..."
BANDIT_BIN="bandit"
if [ -x "./backend/venv/bin/bandit" ]; then
    BANDIT_BIN="./backend/venv/bin/bandit"
fi
"${BANDIT_BIN}" -r backend/apps/ packages/cli/ohlad/ packages/mcp-server/ohlad_mcp/ -ll -x tests/

if command -v semgrep >/dev/null 2>&1; then
    echo "[2/2] Running Semgrep..."
    semgrep scan --config auto backend/apps/ || true
else
    echo "[2/2] Semgrep not installed locally; skipping (enforced in CI)."
fi

echo "---------------------------------------------------------------"
echo "SECURITY SCANNING COMPLETE"
echo "---------------------------------------------------------------"
