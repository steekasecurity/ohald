# Admin & Analyst Guide: Connecting Systems & Running Automation

This guide walks Security Analysts and Admins through deploying **Ohlad**, onboarding native Cloud/SaaS/Revenue/AI connectors, and operating specialty provisioning tools from the Analyst Web Console (`http://localhost:8080`).

---

## 1. Deploy the Appliance in 60 Seconds

```bash
make quickstart
docker compose exec backend python manage.py createsuperuser
```
Sign in at `http://localhost:8080`, visit **Profile (`/profile`)** to enable built-in **TOTP 2FA** (or set `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, and `OIDC_CLIENT_SECRET` in `.env` for SSO), and open **System Connectors (`/connectors`)**.

> **Zero-Token Default (`AI_PROVIDER=none`):** Ohlad runs 100% deterministically out of the box with `$0` LLM cost and zero external AI dependencies. To opt into Gemini 2.5 Flash for ambiguous roles or screenshot parsing, see [`docs/service_connection_guide.md`](service_connection_guide.md).

---

## 2. Configure Your Source of Truth (HRIS or Primary IdP)

### Option A: Rippling / Workday / BambooHR CSV (`HRIS_CSV`)
1. On `/connectors`, click **Add System** $\rightarrow$ select **HRIS CSV (Rippling/Workday/Agnostic)** and check **System of Truth**.
2. Click **Import CSV** on the connector card (or run `ohlad import-hris <ID> employees.csv --preset rippling`).
3. Ohlad normalizes `email`, `name`, `status`, `department`, `title`, and `manager`, automatically evaluating Joiner/Mover/Leaver policies.

### Option B: Google Workspace Primary Directory (`GOOGLE_WORKSPACE`)
1. Select **Google Workspace** on `/connectors` (pre-fills JSON template):
   - **Credentials:** `{"service_account_json": {...}, "webhook_secret": "random-token"}`
   - **Config:** `{"subject_email": "admin@corp.example", "customer_id": "my_customer"}`
2. **Real-Time Push Webhook:** Point Google Admin Push notifications to `POST /api/webhooks/identity/<system_id>/` (verified via `X-Goog-Channel-Token`). Click **Simulate Event** on the card anytime to test Joiner/Leaver triggers safely.
3. **Custom Alias Workflow & HTML Signature Machine:** Click **Aliases & Sig** on the Google Workspace card:
   - **Custom Add Workspace Alias (Live):** Enter a primary email (`alice@corp.example`) and any custom alias (`press@corp.example` or `a.smith@brand2.com`), preview via **Dry-Run**, and click **Add Custom Alias** (or **Remove** on existing aliases). You can also automate aliases in JML policies via `alias:press@corp.example` or CLI `ohlad connector add-gws-alias`.
   - **HTML Signature & Send-As (Stub):** Paste branded HTML (`{{full_name}}`, `{{title}}`, `{{department}}`, `{{alias_email}}`), preview in a sandboxed iframe, save your org template, and stage Gmail Send-As payloads.

---

## 3. Native Connector Reference (`/connectors` One-Click Presets)

Every connector card on `/connectors` pre-populates its exact encrypted `credentials` and `config` JSON schema when selected:

| Connector (`connector_type`) | Syncs | Direct Provisioning / Specialty Capabilities |
| --- | --- | --- |
| **AWS (`AWS`)** | IAM Users, Attached/Inline Policies, Org Accounts | Create/delete IAM users, attach/detach policy ARNs |
| **GCP (`GCP`)** | Project IAM Policy Bindings & Principals | Bind/remove `roles/*` on GCP projects |
| **Microsoft Entra ID (`AZURE_AD`)** | Graph Users, Directory Groups | Enable/disable users, add/remove group members (`IDP_MAPPED` ready) |
| **Atlassian Admin (`ATLASSIAN`)** | Admin Org Users (`/admin/v1/orgs/{org_id}/users`), Product Seats (`jira-software`, `confluence`), Directory Groups & Cloud Sites (`cloud_id`) | Org-wide **`suspend-access` / `restore-access`** + Directory Group grant/revoke (`group:<id>`) |
| **Gong.io (`GONG`)** | Cursor-paginated `/v2/users`, `/v2/workspaces`, and `/v2/permission-profile` | SCIM v2 (`scim_bearer_token`) seat creation, reactivation & deactivation (or automatic Jira escalation when using read-only keys) |
| **GitHub (`GITHUB`)** | Org Members, Outside Collaborators, Teams | Org invites, team memberships, member removal |
| **GitLab (`GITLAB`)** | SaaS Group (`group_id`) or Self-Managed Users & `10..50` Roles | Direct group/project member invite, role elevation, removal/block |
| **Cloudflare (`CLOUDFLARE`)** | Account Members + Zero Trust Access Seats | Invite account members by role name/UUID, revoke seats |
| **Claude.ai (`CLAUDE`)** | Anthropic Admin `/v1/organizations` Users (`claude_code_user`), Invites & Workspaces | Send/revoke org invites, add/remove Workspace members & roles, remove org users |
| **Heymarket (`HEYMARKET`)** | Shared Inboxes (`/v1/inboxes`) & Team Users (`/v1/users`) via HS256 JWT or Bearer | Provision/revoke team users & inbox assignments (`inbox:<id>`) |
| **Chili Piper (`CHILIPIPER`)** | Fire Edge Workspaces, Users & Teams | Create/delete users, assign `team:<id>` / `workspace:<id>`, or `clone:<email>` via `/users/copy` |
| **Salesforce (`SALESFORCE`)** | Users, Profiles, Roles, Permission Sets (+ optional extended org discovery) | **User Profile Cloning + Dynamic Discovery** (`Clone User` modal, CLI, or `clone:<email>` JML policy) |
| **Zoom (`ZOOM`)** | Zoom Users + Zoom Phone Users & Assigned DIDs | Create/deactivate users + **Auto-Assign Unassigned Zoom Phone DID** (`Zoom Phone` modal, CLI, or `zoom_phone:auto[:area_code]`) + DID reclamation on offboarding |
| **Slack (`SLACK`)** | Workspace Members, Guests & Channels | Invite/deactivate SCIM users & manage channel access |
| **SCIM 2.0 (`SCIM`)** & **Custom REST (`CUSTOM_REST`)** | Standard `/Users` & `/Groups` or Studio OpenAPI/JSON manifest | Declarative provisioning & revocation via `SafeHTTPSession` |
| **Jira (`JIRA`)** & **ServiceNow (`SERVICENOW`)** | ITSM Remediation Tracking | Opens tickets for manual apps + **Closed-Loop Jira Verification** (`POST /api/webhooks/jira/<id>/` & 300s Beat re-sync) |

---

## 4. Specialty Workflows

### A. Salesforce User Profile Cloning + Entitlement Discovery
1. On your **Salesforce** card in `/connectors`, click **Clone User**.
2. Enter a reference rep/engineer email (e.g., `top.ae@corp.example`) and click **Discover Entitlements** — Ohlad inspects `/sobjects` and `/sobjects/User/describe` live to list Profile, Role, Feature Flags, custom `__c` User fields, Permission Set Licenses, Managed Package Licenses, Permission Set Groups, Permission Sets, Public Groups/Queues, and Territories.
3. Enter the target email (new hire or existing user), run **Dry-Run Preview**, and click **Execute Clone** (or automate it for every new hire by adding `clone:top.ae@corp.example` to a `BIRTHRIGHT` policy).

### B. Automatic Zoom Phone Number Assignment & Reclamation
1. On your **Zoom** card in `/connectors`, click **Zoom Phone**.
2. Enter the user's email and optional **Preferred Area Code** (e.g., `415`) or **Site ID**.
3. Run **Dry-Run Preview** to see which unassigned DID from `GET /v2/phone/numbers?type=unassigned` will be selected, then click **Assign Number**. When that user is later deprovisioned, Ohlad automatically unassigns the DID back to your pool before deactivating the Zoom account.

### C. Slack Workflow for Disconnected / Manually Reviewed Apps (`DISCONNECTED`)
For legacy or enterprise-gated apps with no API at all:
1. Create a system with `connector_type = DISCONNECTED` and set `system_owner_email` or `system_owner_slack_id`.
2. Trigger collection from the Web Console or CLI (`ohlad request-slack-sync <SYSTEM_ID>`).
3. Ohlad sends a Slack thread to the app owner asking for a **CSV file**, **screenshots**, or a **pasted text list** — sending automatic 24-hour reminders and escalating to Security after 3 unanswered nudges.
4. Replies are parsed (with AI stale-screenshot detection when enabled) into a **Human-in-the-Loop Verification Queue** (`ExtractionVerification`) so an Analyst confirms the extracted list before it enters the Access Review campaign.

---

## 5. Run Access Reviews & Export SOC 2 Evidence

1. Open **Campaigns (`/campaigns`)** $\rightarrow$ select target systems $\rightarrow$ click **Start Campaign**.
2. Triage `REVOKE` (Orphans, Terminated Leavers, `DENY` guardrails) and `DOWNGRADE` recommendations scoped to each target system.
3. Execute approved revocations (Two-Person Separation of Duties enforced) and click **Evidence Pack (`.zip`)** to download the signed PDF executive summary + CSV certification bundle.
