# Changelog

All notable changes to Ohlad are documented in this file.

## [0.1.0] - 2026-12-03

Initial public open-source release of **Ohlad** by [Steeka Security](https://steekasecurity.com/) under the MIT License.

### Highlights
- **Slack Access-Review Workflows for Non-API Apps (`DISCONNECTED`):** Assign an application owner by email or Slack channel for basic-tier SaaS and legacy portals without SCIM/APIs. Automates Slack roster requests, 24-hour reminders, stale screenshot date detection, and 1-click Web Console verification before importing into active reviews.
- **100% Deterministic Governance (`AI_PROVIDER=none` Default, $0 LLM Cost):** Diffs HRIS rosters (Rippling, Workday, BambooHR CSV, or real-time Google Workspace Admin SDK webhooks) against 23 cloud and SaaS systems to flag departed employees, orphan contractor accounts, 90-day inactive seats, and standing admin roles without external LLM calls.
- **Production Safety Brakes:** Two-Person Separation of Duties approvals on high-risk revocations, `DRY_RUN` shadow mode default on JML policies, privileged-only weekly review scope (`PRIVILEGED_ONLY`) that blocks bulk rubber-stamping, and a 10% mass-revocation circuit breaker.
- **Concrete IT Ops Time-Savers:**
  - **Salesforce Profile Cloning:** Runtime discovery and 1-command cloning of a reference user's Profile, Role, Permission Set Groups, Permission Sets, Managed Packages, Public Queues, Territories, and custom `__c` fields.
  - **Closed-Loop Jira Verification ("Trust, Then Verify"):** Automatic target-system re-sync when manual Jira remediation tickets close, raising a `HIGH` `DriftAlert` if access remains active.
  - **Zoom Phone Auto-DID & Google Workspace Aliases:** Day-1 local DID selection (with automatic pool reclamation on offboarding) and custom mailbox alias + sanitized HTML signature management.
- **23 Built-In Connectors + OpenAPI Studio:** Bidirectional support across Google Workspace, Microsoft Entra ID, AWS IAM, GCP IAM, Cloudflare, Atlassian Admin Orgs, GitHub, GitLab, Salesforce, Zoom, Gong SCIM, Claude.ai Admin, Heymarket, Chili Piper, Slack, SCIM 2.0, and SSRF-safe Declarative REST.

### Security & Verification
- **Appliance Hardening:** Multi-tenant `TenantModel` ORM isolation, 3-env-var OIDC Discovery SSO + RFC 6238 TOTP MFA + `HttpOnly` refresh cookies, `MultiFernet` encrypted credential vault with key rotation (`manage.py rotate_encryption_key`), DNS-pinning `SafeHTTPSession` SSRF defense, and row-locked SHA-256 `AuditLog` hash chains (`ohlad verify --ledger-integrity`).
- **Automated Test & SAST/DAST Suite:** `306` backend/CLI/MCP `pytest` tests (with external network sockets blocked), `28` frontend `Vitest` tests, Playwright Chromium E2E workflows, `Bandit` SAST (`0 High / 0 Medium`), `Schemathesis` OpenAPI fuzzing, `OWASP ZAP` baseline scanning, and CycloneDX SBOM generation.
