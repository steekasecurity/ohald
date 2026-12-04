# Ohlad End-to-End Demo Playbook

This playbook walks through showcasing **Ohlad** across the Analyst Web Console (`http://localhost:8080`), CLI (`ohlad`), real-time **Google Workspace Identity Webhooks**, **Salesforce User Cloning**, **Zoom Phone Auto-DID Provisioning**, **Connector Studio**, and **Conversational JIT Access**.

---

## 0. Bootstrap the Acme Corp Demo Environment

```bash
make quickstart-demo   # Or `make bootstrap-demo` on an already running stack
```

This seeds **Acme Corp Demo** with:
- **Admin Login:** `admin@ohlad.demo` / `OhladDemo!2026`
- **Analyst Login (for Two-Person SoD):** `analyst@ohlad.demo` / `OhladDemo!2026`
- **Connected Systems:** Rippling HRIS (`System of Truth`), Google Workspace Primary IdP (inbound webhook + Live Custom Alias Manager + HTML Signature Machine stub), GitHub Enterprise, AWS Production, Salesforce CRM, Slack Enterprise Grid, Jira Cloud ITSM, and Linear Engineering (`CUSTOM_REST` Declarative Connector Studio manifest) — plus one-click presets on `/connectors` for **Atlassian Admin (Orgs)**, **Gong.io**, **GitLab**, **Cloudflare**, **Claude.ai (Anthropic Admin)**, **Heymarket**, **Chili Piper**, and **Zoom + Zoom Phone**.
- **Active CISO Policies:** `Engineering Birthright — GitHub Enterprise`, `Zero-Day Leaver Cross-System Kill-Switch`, and `Sales Production AWS Deny Guardrail`.
- **Active Review Campaign:** Terminated Leaver (`bob.leaver@ohlad.demo`), Orphan Contractor (`ghost.contractor@external-dev.io`), and Zero-Write Admin Downgrade (`dave.sre@ohlad.demo`).

---

## Use Case 1: Real-Time Google Workspace Joiner & Leaver Webhooks

1. **Simulate a New Engineering Hire Enabled in Google Workspace (`CREATE_USER`):**
   ```bash
   make simulate-gws-joiner
   ```
   - Ohlad verifies `X-Goog-Channel-Token` / `X-Ohlad-Signature`, creates `maya.patel@ohlad.demo`, evaluates the `BIRTHRIGHT` policy, queues a GitHub `member` `PROVISION` action, and appends a SHA-256 `AuditLog` hash.
2. **Simulate an Employee Suspended in Google Workspace (`SUSPEND_USER`):**
   ```bash
   make simulate-gws-leaver
   ```
   - Ohlad marks `jordan.lee@ohlad.demo` inactive and automatically queues cross-system `REVOKE` kill-switch actions across GitHub, AWS, Slack, and Linear.
   - You can also trigger both events in 1 click from the Web Console at `http://localhost:8080/connectors` $\rightarrow$ **Simulate Event**.

---

## Use Case 2: Specialty GTM & Workspace Onboarding Automation

1. **Salesforce User Profile Cloning + Dynamic Discovery:**
   - On `/connectors`, click **Clone User** on the **Salesforce** card (or run `ohlad connector clone-salesforce`).
   - Discover a reference AE's live Profile, Role, Feature Flags, custom `__c` User fields, Permission Set Licenses, Managed Package Licenses, Permission Set Groups, Permission Sets, Public Groups/Queues, and Territories, preview the Dry-Run diff, and clone onto a new hire (or set `clone:<email>` in a `BIRTHRIGHT` policy).
2. **Zoom Phone Auto-DID Assignment & Reclamation:**
   - On any **Zoom** card, click **Zoom Phone** (or run `ohlad connector assign-zoom-phone`) to provision Zoom Phone and auto-pick an unassigned DID matching a preferred area code (e.g., `415`). When the user is offboarded, Ohlad reclaims the DID back to the unassigned pool automatically.
3. **Custom Google Workspace Alias Manager + HTML Signature Machine:**
   - On the **Google Workspace** card, click **Aliases & Sig** (or run `ohlad connector add-gws-alias`) to look up existing user aliases, Dry-Run preview, and add or remove custom aliases live (`users.aliases.insert`), or switch to the **HTML Signature & Send-As (Stub)** tab to preview sanitized HTML templates inside `<iframe sandbox="" />`.
4. **Slack Workflow for Disconnected / Manually Reviewed Apps:**
   - For any `DISCONNECTED` app with no API, trigger `ohlad request-slack-sync <SYSTEM_ID>`: Ohlad DMs the app owner in Slack, collects CSV/screenshot/text replies right in the thread (with stale-screenshot checks & 24h reminders), and stages extracted users for 1-click Analyst confirmation.

---

## Use Case 3: Near-Real-Time Access Review, Closed-Loop Jira & SOC2 Evidence Pack

1. Open `http://localhost:8080/campaigns` (or run `ohlad start-review` via CLI).
2. Triage deterministic `$0`-token findings scoped to each target system (`[Orphan]`, `[Terminated]`, and `0`-write standing admin `DOWNGRADE`).
3. Approve & execute Strong-Gate revocations (with Two-Person Separation of Duties). For ticket-backed systems, Ohlad's **"Trust, then Verify"** `TicketRemediationTracker` re-syncs the target system when the Jira ticket closes and raises a `HIGH` `DriftAlert` if access still exists.
4. Click **Evidence Pack** to export the signed PDF + CSV ZIP certification bundle.

---

## Use Case 4: Near-Real-Time Connector Studio

1. Open `http://localhost:8080/connectors` $\rightarrow$ **Connector Studio** (or run `ohlad connector generate`).
2. Paste an OpenAPI 3.x spec or sample user JSON, select `Bearer`, `Custom API Key Header`, `HTTP Basic`, or `OAuth2 Client Credentials`, preview live normalized users under `SafeHTTPSession` SSRF protection, and click **Generate & Activate** — zero Python code deployment required.

---

## Use Case 5: Conversational Slack JIT Access with Separation of Duties

1. An engineer messages the Ohlad Slack Bot:
   ```text
   I need PowerUserAccess on AWS Production for 60 minutes to roll back payment worker.
   ```
2. Ohlad runs prompt-injection guardrails, opens a **Jira REST API v3** ticket, stages `TemporalAccessGrant(status=PENDING_APPROVAL)`, and posts an interactive **Approve / Deny** card to the security approval channel.
3. Self-approval by the requester is blocked; once a second authorized reviewer clicks **Approve**, Ohlad provisions access and Celery Beat automatically revokes it upon expiration.
