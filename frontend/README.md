# Ohlad Analyst Web Console (`frontend/`)

React + TypeScript + Vite single-page web console for Security Analysts and CISOs administering **Ohlad**. Served in Docker/production behind a hardened non-root Nginx SPA/API proxy on port `8080`.

---

## Key Capabilities & Screens

- **Overview Dashboard (`/`)**: Live posture metrics across connected systems, active campaigns, pending reviews, orphan/stale findings, and recent SHA-256 audit events.
- **System Connectors & JML Studio (`/connectors`)**:
  - One-click JSON credential/config presets for **Google Workspace**, **Atlassian Admin (Orgs)**, **Gong.io**, **Microsoft Entra ID**, **AWS**, **GCP**, **GitHub**, **GitLab**, **Cloudflare**, **Claude.ai (Anthropic Admin)**, **Heymarket**, **Chili Piper**, **Salesforce**, **Zoom + Zoom Phone**, **Slack**, **Jira**, **SCIM 2.0**, and **Rippling HRIS CSV**.
  - **Near-Real-Time Connector Studio**: Generate and dry-run preview SSRF-safe `DeclarativeRESTConnector` manifests from OpenAPI 3.x specs or sample JSON payloads.
  - **Salesforce User Clone & Discovery Modal (`SalesforceCloneDialog.tsx`)**: Inspect any reference Salesforce user's live entitlements (Profile, Role, Feature Flags, custom `__c` fields, Permission Set Licenses, Managed Package Licenses, Permission Set Groups, Permission Sets, Public Groups/Queues, and Territories), preview a Dry-Run diff, and clone onto a new or existing Salesforce user.
  - **Zoom Phone Auto-DID Modal (`ZoomPhoneDialog.tsx`)**: Provision/enable Zoom Phone and preview or assign an unassigned DID filtered by preferred area code and site ID.
  - **Custom Google Workspace Alias Manager + HTML Signature Machine (`WorkspaceAliasSignatureDialog.tsx`)**: Look up existing Google Directory aliases on a primary account, Dry-Run preview, add or remove custom aliases live (`users.aliases.insert` / `delete`), or switch to the **HTML Signature & Send-As (Stub)** tab to edit sanitized HTML templates inside `<iframe sandbox="" />`.
  - **Inbound Identity Webhook Simulator & Closed-Loop Jira Reconciliation**: Trigger simulated Google Workspace Joiner/Leaver push events and reconcile closed Jira tickets on demand.
- **Access Review Campaigns (`/campaigns`)**: Launch deterministic (`$0` token) or Gemini-assisted reviews, triage `REVOKE` / `DOWNGRADE` / `GRANT` findings scoped per target system, enforce Two-Person Separation of Duties on revocations, and export signed **SOC 2 Evidence Packs (`.zip`)**.
- **Audit Ledger (`/audit`)**: Inspect immutable `AuditLog` entries and run live SHA-256 hash-chain integrity verification (`/api/auditlogs/verify/`).
- **Appliance Auth & Analyst Profile (`/login`, `/profile`)**: Supports local login with built-in **RFC 6238 TOTP 2FA**, `HttpOnly` refresh cookies, and automatic **Enterprise OIDC SSO** (`Google Workspace`, `Okta`, `Entra ID`) when configured on the backend.

---

## Local Development & Verification

```bash
cd frontend
npm install

# Start Vite dev server (proxies /api to http://localhost:8000)
npm run dev

# Run Vitest unit & integration suite
npm test -- --run

# Build production SPA bundle
npm run build
```
