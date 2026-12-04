# Ohlad: Access Reviews for Apps Without APIs, 2-Min Onboarding & Deterministic Offboarding

Built and maintained by [**Steeka Security**](https://steekasecurity.com/) (`paul@steekasecurity.com`) · [**Trust Architecture (`TRUST.md`)**](TRUST.md) · [**Threat Model**](docs/THREAT_MODEL.md) · [**Security CI Pipeline**](.github/workflows/security.yml) · [**`v0.1.0` Release Notes**](CHANGELOG.md)

Half the tools in a 100-to-1,000 person company lock SCIM and admin APIs behind enterprise pricing tiers. The rest leave you copying CSVs for SOC 2, clicking through 15 Salesforce screens for every new hire, and hoping IT actually removed a departing contractor after closing the Jira ticket.

**Ohlad** is a self-hosted governance and lifecycle appliance that runs on one Docker VM. It automates Slack access-review workflows for non-API apps, diffs HRIS rosters against 23 cloud and SaaS connectors at **$0 LLM cost (`AI_PROVIDER=none`)**, and enforces two-person approvals with a 10% mass-revocation kill switch.

| Engineering & Test Rigor | Defense-in-Depth Controls | Execution Modes |
| --- | --- | --- |
| **`306` Pytest + `28` Vitest + Playwright E2E** | **`Bandit 0 High/Med` · OIDC + TOTP MFA · SHA-256 Audit Ledger** | **100% Deterministic (`AI_PROVIDER=none`, $0 LLM)** or **Optional Gemini** |

<p align="center">
  <img src="docs/assets/ohlad-readme-demo.gif" alt="Ohlad 25-Second Interactive Product Walkthrough" width="100%" />
</p>

---

## Built for Real IT & GRC Pain Points

1. **Kill the "SCIM / SSO Tax" (Automated Slack Reviews for Apps Without APIs):**
   - Basic SaaS plans and legacy portals rarely expose SCIM or user-list APIs. Instead of paying 3x for an "Enterprise" tier just to pass an audit, register the app as `DISCONNECTED` and assign a Slack owner or channel.
   - Ohlad opens a Slack thread asking the app owner for a CSV export, screenshot, or pasted email list, sends automatic 24-hour reminders, flags stale screenshot dates, and stages extracted accounts in a **Web Console Verification Queue** for 1-click analyst import.
2. **Zero AI Hype Touching Production (`AI_PROVIDER=none` Default + Hard Safety Brakes):**
   - **100% Deterministic by Default:** Out of the box, Ohlad makes zero external LLM calls. Access reviews, orphan-account detection, 90-day inactivity checks, and Governance Copilot queries run deterministically against your database at **$0 token cost**.
   - **Two-Person Approvals & 10% Kill Switch:** High-risk revocations require a second operator (Separation of Duties), policies default to `DRY_RUN` shadow mode, and a **10% blast-radius circuit breaker** halts bulk revocations automatically if a bad HRIS CSV is uploaded.
   - **Weekly Privileged Admin Checks (`PRIVILEGED_ONLY`):** Audit Admins, Owners, Root roles, and non-human Service Accounts weekly while blocking bulk rubber-stamp approvals on privileged roles.
3. **Concrete Ops Time-Savers (Built by People Who Have Done IT Ops):**
   - **1-Command Salesforce Profile Cloning:** Inspects a top rep's live Salesforce account at runtime and clones their Profile, Role, Permission Set Groups, Permission Sets, Managed Packages, Public Queues, Territories, and custom `__c` fields onto a new hire.
   - **Closed-Loop Jira Verification ("Trust, Then Verify"):** When an app cannot be revoked over API, Ohlad opens a Jira or ServiceNow ticket and automatically re-syncs the target system after the ticket closes to verify the user is *actually* gone (firing a `HIGH` `DriftAlert` if the account is still active).
   - **Day-1 Zoom Phone Auto-DID & Google Workspace Aliases:** Assigns an available local Zoom Phone number matching your preferred area code on Day 1 (reclaiming it to the pool on offboarding) and manages custom Google Workspace mailbox aliases (`press@`, `sales@`) plus allowlisted HTML signatures.
4. **23 Built-In Connectors + SSRF-Safe OpenAPI Studio:**
   - **Read & Direct Write/Revoke (17):** Google Workspace, Microsoft Entra ID, AWS IAM, GCP IAM, Cloudflare (Account + Zero Trust), Atlassian Admin Orgs, GitHub, GitLab, Salesforce, Zoom (+ Phone), Gong SCIM, Claude.ai Admin, Heymarket, Chili Piper, Slack, SCIM 2.0, and Custom Declarative REST.
   - **HRIS, ITSM & Roster Sources:** Rippling / Workday / BambooHR CSV Mapper, Real-Time Google Workspace Admin SDK Push Webhooks (`CREATE_USER` / `SUSPEND_USER`), Jira Cloud ITSM, ServiceNow, and Slack-Owned Disconnected Apps.

---

## Spin Up the Turnkey Demo in 60 Seconds

```bash
git clone https://github.com/steekasecurity/ohlad.git
cd ohlad
make demo
```
- **Analyst Web Console:** `http://localhost:8080`
  - **Admin Login:** `admin@steekasecurity.demo` / `OhladDemo!2026`
  - **Analyst Login:** `analyst@steekasecurity.demo` / `OhladDemo!2026` (for testing Two-Person approvals)
- **Clean Production Appliance (No Demo Data):** `make quickstart`
- **Slide Deck & Quickstart Guide (PDF):** [`docs/Ohlad_Architecture_and_Analyst_Quickstart_Deck.pdf`](docs/Ohlad_Architecture_and_Analyst_Quickstart_Deck.pdf)

---

## Security & Verification Rigor

Security engineers should never have to take an access tool on faith. Inspect our controls and run the full verification suite locally:

- **[`TRUST.md`](TRUST.md) & [`docs/THREAT_MODEL.md`](docs/THREAT_MODEL.md):** Multi-tenant ORM isolation (`TenantModel` fail-closed filtering), `MultiFernet` encrypted credential vault with key rotation (`write_only=True` API masking), DNS-pinning SSRF protection (`SafeHTTPSession`), and row-locked SHA-256 `AuditLog` hash chains.
- **[`.github/workflows/security.yml`](.github/workflows/security.yml):** Every push runs `pip-audit`, `Bandit` + `Semgrep` SAST, `306` backend/CLI/MCP `pytest` tests (with external network sockets blocked), `28` frontend `Vitest` tests, `Schemathesis` OpenAPI fuzzing, `OWASP ZAP` DAST baseline scans, and CycloneDX SBOM generation.
- **Least-Privilege Connector Scopes & Terraform:** Start every connector in **Read-Only Audit Mode** before enabling write scopes using [`docs/CONNECTOR_PERMISSIONS_MATRIX.md`](docs/CONNECTOR_PERMISSIONS_MATRIX.md) and copy-paste Terraform modules under [`infra/terraform-examples/connectors/`](infra/terraform-examples/connectors/):
  - [AWS IAM Policy](infra/terraform-examples/connectors/aws-iam/main.tf) · [GCP Custom Role](infra/terraform-examples/connectors/gcp-iam/main.tf) · [Cloudflare Scoped Token](infra/terraform-examples/connectors/cloudflare-token/main.tf) · [Google Workspace Delegation](infra/terraform-examples/connectors/google-workspace-dwd/README.md)

```bash
make verify          # 306 Backend, CLI & MCP pytest tests + Ruff lint + OpenAPI schema validation
make test-e2e        # Full-stack REST + CLI + Vitest + Playwright Chromium browser E2E suites
make security-scan   # Bandit SAST scan across backend/ and packages/ (0 High / 0 Medium)
```

---

## CLI & MCP Server (`ohlad` & `ohlad-mcp`)

Automate reviews from CI/cron with the `ohlad` CLI, or connect Claude Desktop / Cursor to `ohlad-mcp` (all mutating MCP tools default to `dry_run=True` and redact sensitive fields):

```bash
pip install -e packages/cli -e packages/mcp-server
ohlad auth --email admin@steekasecurity.demo

# Start a weekly Privileged Access Review (Admins, Owners & Service Accounts only)
ohlad start-review "Weekly Admin Check" --all --scope PRIVILEGED_ONLY

# Clone a top rep's Salesforce profile onto a new hire or assign a local Zoom Phone DID
ohlad connector clone-salesforce --system-id 6 --source rep@company.com --target-email newhire@company.com --execute
ohlad connector assign-zoom-phone --system-id 7 --email newhire@company.com --area-code 415 --execute
ohlad connector add-gws-alias --system-id 2 --primary-email alice@company.com --alias-email press@company.com --execute

# Cryptographically verify the SHA-256 tamper-evident audit ledger
ohlad verify --ledger-integrity
```

---

## Documentation
- [Trust & Security Architecture (`TRUST.md`)](TRUST.md)
- [Threat Model (`docs/THREAT_MODEL.md`)](docs/THREAT_MODEL.md)
- [Release Changelog (`CHANGELOG.md`)](CHANGELOG.md)
- [Slide Deck & Practical Use-Case Guide (PDF)](docs/Ohlad_Architecture_and_Analyst_Quickstart_Deck.pdf)
- [Connector Permissions Matrix](docs/CONNECTOR_PERMISSIONS_MATRIX.md)
- [Admin & Connector Setup Guide](docs/admin_setup_guide.md)
- [Getting Started: First Access Review](docs/getting_started_review.md)
- [Production Deployment Guide](docs/DEPLOYMENT.md)
- [Enterprise OIDC & Secrets Guide](docs/ENTERPRISE_INTEGRATION_GUIDE.md)
- [Code Architecture](docs/ARCHITECTURE.md)
- [Security Policy (`paul@steekasecurity.com`)](SECURITY.md)
- [MIT License (`Copyright (c) 2026 Steeka Security`)](LICENSE)
- [Trademark Policy](TRADEMARKS.md)
