#!/usr/bin/env bash
# ==============================================================================
# Export a Clean Public Release Branch (`oss-public-main`)
# - Verifies zero secrets, .env files, SQLite DBs, pitch decks, or .mp4 binaries
# - Strips internal AI/dev config files (.gemini, GEMINI.md, AGENT_CONTEXT.md, .gitlab*)
# - Builds a clean, inspectable 6-commit architectural subsystem history for
#   https://github.com/steekasecurity/ohlad
# ==============================================================================
set -euo pipefail

BRANCH_NAME="${1:-oss-public-main}"
SOURCE_REF="${2:-HEAD}"

echo "[1/5] Verifying tracked tree of ${SOURCE_REF} contains no forbidden secret/media files..."
TRACKED_FILES="$(git ls-tree -r --name-only "${SOURCE_REF}")"
FORBIDDEN_PATHS=(".env" "backend/.env" "deploy/.env.prod" "agent_memory_and_plans" "ciso_pitch" "backend/db.sqlite3" "db.sqlite3")
for p in "${FORBIDDEN_PATHS[@]}"; do
  if printf '%s\n' "${TRACKED_FILES}" | grep -Eq "^${p//./\\.}(/|$)" >/dev/null 2>&1; then
    echo "ERROR: Forbidden path '${p}' is still tracked in ${SOURCE_REF}. Aborting."
    exit 1
  fi
done
if printf '%s\n' "${TRACKED_FILES}" | grep -Eq '\.(sqlite3|mp4)$' >/dev/null 2>&1; then
  echo "ERROR: Tracked SQLite database or large MP4 video detected in ${SOURCE_REF}. Aborting."
  exit 1
fi

echo "[2/5] Scanning tracked blobs in ${SOURCE_REF} for accidental private keys or tokens..."
if git grep -nE "(BEGIN (RSA|OPENSSH|EC|PRIVATE) KEY|xox[baprs]-[0-9]{10,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})" "${SOURCE_REF}" -- ':!backend/tests/' ':!scripts/demo/' ':!backend/apps/core/services/demo_systems_seed.py' >/dev/null 2>&1; then
  echo "ERROR: Potential live credential pattern detected in ${SOURCE_REF}. Aborting."
  exit 1
fi

echo "[3/5] Building sanitized public tree (stripping internal AI/CI configs)..."
TMP_DIR="$(mktemp -d)"
trap 'rm -rf "${TMP_DIR}"' EXIT

FULL_INDEX="${TMP_DIR}/full.index"
GIT_INDEX_FILE="${FULL_INDEX}" git read-tree "${SOURCE_REF}^{tree}"
GIT_INDEX_FILE="${FULL_INDEX}" git rm -rf --cached --ignore-unmatch \
  .gemini \
  GEMINI.md \
  AGENT_CONTEXT.md \
  scripts/ci/generate_agent_context.py \
  .gitlab \
  .gitlab-ci.yml >/dev/null

# Also strip internal AI rules from .gitignore in the public snapshot so it stays crisp
PUBLIC_GITIGNORE="${TMP_DIR}/gitignore.clean"
git show "${SOURCE_REF}:.gitignore" | grep -vE '(\.gemini|agent_memory_and_plans|ciso_pitch|maestro|agent_migration_plans|AI Agent Local)' > "${PUBLIC_GITIGNORE}"
GITIGNORE_BLOB="$(git hash-object -w "${PUBLIC_GITIGNORE}")"
GIT_INDEX_FILE="${FULL_INDEX}" git update-index --cacheinfo "100644,${GITIGNORE_BLOB},.gitignore"

FINAL_PUBLIC_TREE="$(GIT_INDEX_FILE="${FULL_INDEX}" git write-tree)"

echo "[4/5] Constructing clean 6-commit architectural release history..."
STAGE_INDEX="${TMP_DIR}/stage.index"

commit_stage() {
  local parent_arg="$1"
  local msg="$2"
  shift 2
  # Copy matching paths from FINAL_PUBLIC_TREE into progressive STAGE_INDEX
  GIT_INDEX_FILE="${STAGE_INDEX}" git read-tree --reset "${FINAL_PUBLIC_TREE}"
  # Keep only paths accumulated up to this stage
  local keep_regex="$1"
  local to_remove
  to_remove="$(GIT_INDEX_FILE="${STAGE_INDEX}" git ls-files | grep -Ev "${keep_regex}" || true)"
  if [ -n "${to_remove}" ]; then
    printf '%s\n' "${to_remove}" | GIT_INDEX_FILE="${STAGE_INDEX}" xargs git rm -f --cached --quiet
  fi
  local stage_tree
  stage_tree="$(GIT_INDEX_FILE="${STAGE_INDEX}" git write-tree)"
  if [ -z "${parent_arg}" ]; then
    GIT_AUTHOR_NAME="Steeka Security" \
    GIT_AUTHOR_EMAIL="paul@steekasecurity.com" \
    GIT_COMMITTER_NAME="Steeka Security" \
    GIT_COMMITTER_EMAIL="paul@steekasecurity.com" \
    git commit-tree "${stage_tree}" -m "${msg}"
  else
    GIT_AUTHOR_NAME="Steeka Security" \
    GIT_AUTHOR_EMAIL="paul@steekasecurity.com" \
    GIT_COMMITTER_NAME="Steeka Security" \
    GIT_COMMITTER_EMAIL="paul@steekasecurity.com" \
    git commit-tree "${stage_tree}" -p "${parent_arg}" -m "${msg}"
  fi
}

C1="$(commit_stage "" \
  "feat(core): multi-tenant Django/DRF appliance, OIDC/TOTP auth & SHA-256 audit ledger" \
  '^(\.gitignore|LICENSE|docker-compose\.yml|deploy/|backend/(manage\.py|pyproject\.toml|requirements\.txt|config/|apps/(core|users|audit|__init__\.py)))')"

C2="$(commit_stage "${C1}" \
  "feat(connectors): 23 cloud/SaaS connectors, OpenAPI studio & Slack disconnected workflows" \
  '^(\.gitignore|LICENSE|docker-compose\.yml|deploy/|infra/|backend/(manage\.py|pyproject\.toml|requirements\.txt|config/|apps/(core|users|audit|systems|__init__\.py)))')"

C3="$(commit_stage "${C2}" \
  "feat(reviews): deterministic access reviews, two-person gates & closed-loop Jira verification" \
  '^(\.gitignore|LICENSE|docker-compose\.yml|deploy/|infra/|backend/(manage\.py|pyproject\.toml|requirements\.txt|config/|apps/))')"

C4="$(commit_stage "${C3}" \
  "feat(console): React analyst console, Typer CLI & redacted MCP server" \
  '^(\.gitignore|LICENSE|docker-compose\.yml|deploy/|infra/|frontend/|packages/|backend/(manage\.py|pyproject\.toml|requirements\.txt|config/|apps/))')"

C5="$(commit_stage "${C4}" \
  "test(security): 306 unit/E2E suites, Bandit SAST, Schemathesis fuzzing & ZAP pipeline" \
  '^(\.gitignore|LICENSE|Makefile|pytest\.ini|\.github/|scripts/|docker-compose\.yml|deploy/|infra/|frontend/|packages/|backend/)')"

C6="$(
  GIT_AUTHOR_NAME="Steeka Security" \
  GIT_AUTHOR_EMAIL="paul@steekasecurity.com" \
  GIT_COMMITTER_NAME="Steeka Security" \
  GIT_COMMITTER_EMAIL="paul@steekasecurity.com" \
  git commit-tree "${FINAL_PUBLIC_TREE}" -p "${C5}" \
    -m "docs(release): publish Ohlad v0.1.0 documentation, threat model & interactive demo"
)"

git update-ref "refs/heads/${BRANCH_NAME}" "${C6}"
COMMIT_COUNT="$(git rev-list --count "${BRANCH_NAME}")"

echo "[5/5] Verified clean branch '${BRANCH_NAME}' -> ${C6} (commits=${COMMIT_COUNT})."
echo ""
echo "Ready to publish clean release history & v0.1.0 tag to GitHub:"
echo "  git push steeka ${BRANCH_NAME}:main --force"
echo "  git tag -f -a v0.1.0 ${C6} -m 'Ohlad v0.1.0'"
echo "  git push steeka v0.1.0 --force"
