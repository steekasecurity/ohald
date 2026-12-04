# Ohlad Platform: Trust & Security Architecture

## 1. Security-by-Design Principles
Ohlad is engineered for CISOs and Security Analysts who require deterministic governance, defense-in-depth appliance security, and mathematically verifiable audit evidence.

### Strict Multi-Tenant Isolation
- **ORM Isolation:** Every tenant-bound model inherits from `TenantModel`, enforcing an automatic `organization_id` filter via `TenantMiddleware` and failing closed (`.none()`) when unauthenticated.
- **Serializer IDOR Protection:** `TenantModelSerializer` makes `organization_id` read-only and scopes all relational ForeignKey fields strictly to the caller's organization.

### Hardened Appliance Authentication
- **Enterprise OIDC SSO (3 Env Vars):** Native OIDC Discovery + JWKS (`RS256`/`ES256`) verification for Google Workspace, Okta, and Microsoft Entra ID (`OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`), with optional password-login disablement (`AUTH_PASSWORD_LOGIN_ENABLED=False`).
- **Built-In RFC 6238 TOTP MFA & `HttpOnly` Cookies:** Encrypted per-user TOTP 2FA with replay protection and rotated `HttpOnly` refresh cookies (`ohlad_refresh`).

### Encrypted Secrets Vault & Unified SSRF Defense
- **Fernet Vault + Key Rotation:** Connector credentials (`System.credentials`) are encrypted at rest via `MultiFernet` (`manage.py rotate_encryption_key`), masked (`write_only=True`) in all API responses, and excluded from history tables; optional AWS/GCP KMS secret loading is supported in cloud deployments.
- **SSRF Protection:** Outbound HTTP connectors execute through `SafeHTTPSession` (DNS IP validation blocking RFC1918/loopback/cloud-metadata addresses and disabling blind redirects).

### Human-in-the-Loop (HITL), Separation of Duties & Closed-Loop Verification
- **Shadow Mode & Blast-Radius Guardrails:** JML policies default to `DRY_RUN`, enforce **Two-Person Separation of Duties** on approvals, and trip a **10% blast-radius circuit breaker** on bulk revocations.
- **"Trust, Then Verify" ITSM Tracking:** Closed Jira remediation tickets automatically trigger a live target-system re-sync (`TicketRemediationTracker`) and raise `HIGH` `DriftAlert` notifications if access remains active.

### Immutable Cryptographic Evidence Ledger
- **SHA-256 Hash Chain:** Every `AuditLog` entry hashes its payload alongside `previous_hash` under row-level locking (`SELECT ... FOR UPDATE`), verifiable anytime via `/api/auditlogs/verify/` or `ohlad verify --ledger-integrity`.
- **Full Row History:** `django-simple-history` records actor-attributed row mutations across all domain tables.

---

## 2. Testing & Quality Assurance
- **Automated Verification (`make verify` & `make test-e2e`):** `306` backend/CLI/MCP `pytest` tests + `28` frontend `Vitest` tests + Playwright Chromium browser E2E suites run with external network socket isolation, Ruff linting, `<= 250` LOC module enforcement, and automatic OpenAPI 3.0 schema verification.
- **Static & Dynamic Security Analysis (`make security-scan` & CI):** `Bandit` + `Semgrep` SAST (`0 High / 0 Medium` findings), `pip-audit`, `Schemathesis` OpenAPI fuzzing, `OWASP ZAP` baseline scans, and CycloneDX SBOM generation run in [`.github/workflows/security.yml`](.github/workflows/security.yml).

---

## 3. Compliance Mapping
| Control | Implementation |
| --- | --- |
| **SOC 2 CC6.1 / CC6.2 (Logical Access & Onboarding)** | OIDC/TOTP MFA, multi-tenant RBAC, Birthright JML, Salesforce Profile Cloning & Zoom Phone lifecycle. |
| **SOC 2 CC6.3 (Timely Access Removal)** | Real-time Google Workspace Leaver kill-switches, snapshot deletion pruning, 60s JIT auto-expiry, and Jira closed-loop verification. |
| **SOC 2 CC7.2 (Anomaly & Drift Monitoring)** | Continuous `DriftAlert` detection and outbound Slack/Teams webhook alerts. |
| **ISO 27001 A.5.18 / SOX ITGC** | Two-Person Separation of Duties, SHA-256 tamper-evident `AuditLog`, and signed PDF + CSV Evidence Packs. |
