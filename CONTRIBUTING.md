# Contributing to Ohlad

Thank you for your interest in contributing to **Ohlad**! We welcome community contributions to make continuous access governance, declarative SaaS connectors, and automated Joiner–Mover–Leaver (JML) provisioning accessible to every security team.

---

## 1. Zero-Friction Developer Certificate of Origin (DCO)

We do **not** require a Contributor License Agreement (CLA). All contributions remain inbound=outbound under the [MIT License](LICENSE).

Instead, we ask contributors to sign off commits under the standard [Developer Certificate of Origin (DCO 1.1)](https://developercertificate.org/) using `git commit -s`:

```bash
git commit -s -m "feat(connectors): add Okta SCIM pagination support"
```

This appends a `Signed-off-by: Your Name <you@example.com>` trailer certifying that you wrote the contribution or otherwise have the right to submit it under the repository's MIT License.

---

## 2. Development Workflow (Trunk-Based + TDD)

1. **Fork & Branch:** Create a focused feature branch from `main` (e.g., `feat/my-connector` or `fix/audit-chain`).
2. **Red-Green-Refactor TDD:**
   - **Red:** Write a failing test under `backend/tests/`, `packages/cli/tests/`, or `frontend/src/` first.
   - **Green:** Implement the minimum Service Layer or UI change to make the test pass.
   - **Refactor:** Keep modules clean, typed, and strictly **under 250 lines** per backend Python file.
3. **Verify Locally Before Opening a PR:**

```bash
make verify          # Runs backend + CLI pytest suite, Ruff, and AGENT_CONTEXT/OpenAPI sync
make security-scan   # Runs Bandit SAST across backend/ and packages/
cd frontend && npm test -- --run && npm run build
```

---

## 3. Coding & Architectural Standards

- **Service Layer Pattern:**
  - **Views (`views/`):** Validate HTTP inputs, invoke Services, and serialize responses. Zero business logic in Views.
  - **Services (`services/`):** Contain all business logic, wrapped in `transaction.atomic()` for multi-write DB blocks, with Google-style docstrings and Python type annotations.
  - **Models (`models/`):** Inherit from `TenantModel` for tenant-scoped data and attach `history = HistoricalRecords()`.
- **250-Line Module Cap:** Every Python file under `backend/apps/` and `backend/config/` (excluding `migrations/`) must stay `<= 250` lines (enforced automatically by `pytest`).
- **Network Isolation in Tests:** Outbound network calls are strictly prohibited in tests; mock external HTTP/SDK clients via `pytest-mock` or `unittest.mock`.
- **SSRF & Secret Safety:** Route outbound webhook/connector HTTP calls through `apps.core.utils.http_safety.safe_http_request`, store credentials only inside Fernet-encrypted `EncryptedTextField` columns, and never commit `.env` files or API keys.

---

## 4. Security Vulnerabilities

If you discover a security vulnerability, do **NOT** open a public GitHub issue. Please follow our [Security Policy (SECURITY.md)](SECURITY.md).
