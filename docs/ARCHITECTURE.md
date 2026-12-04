# Ohlad Platform Code Architecture Documentation

This document serves as the definitive engineering blueprint for the **Ohlad** platform. It describes the modular structure, strict Service Layer boundaries, security controls, and connector/provisioning subsystems across our monolithic repository.

---

## 1. System Overview & Domain Map

Ohlad is structured as a **Modular Monolith** with a strict Python/Django Service Layer backend (`<= 250` LOC per module), a React + TypeScript + Vite Analyst Web Console, and installable CLI & MCP Server packages.

```text
ohlad/
├── backend/                # Django 5 / DRF Project Root (all modules <= 250 LOC)
│   ├── config/settings/    # Split base.py & hardened prod.py
│   ├── apps/               # Functional Domains
│   │   ├── core/           # TenantModel, TenantMiddleware, SafeHTTPSession SSRF guard, MultiFernet
│   │   ├── users/          # Custom User RBAC, OIDC SSO, RFC 6238 TOTP MFA, HttpOnly refresh cookies
│   │   ├── systems/        # 23 ConnectorTypes, Connector Studio, SFDC Clone, Zoom Phone, JML & Webhooks
│   │   ├── reviews/        # Deterministic + AI review engine, Jira TicketRemediationTracker, Slack JIT
│   │   └── audit/          # SHA-256 hash-chained AuditLog, DriftAlert, outbound Slack/Teams webhooks
│   └── tests/              # Unified unit/, integration/, and e2e/ pytest suites
├── frontend/               # React + TypeScript + Vite Analyst Web Console (Nginx non-root SPA on :8080)
├── packages/
│   ├── cli/                # `ohlad` Typer CLI
│   └── mcp-server/         # `ohlad-mcp` Model Context Protocol server
├── deploy/                 # Production Linux VM Docker Compose, Nginx proxy, pg_dump backup scripts
└── docs/                   # Engineering, deployment, security, and analyst manuals + PDF deck
```

---

## 2. Strict Service Layer & 250-Line Modularity Rule

To keep business logic 100% unit-testable and AI-auditable, Ohlad enforces two architectural invariants verified continuously in CI (`make verify`):

```text
[ Web Console (:8080) / CLI / MCP / Slack / Inbound Webhooks ]
                             |
                             v
         [ Views (apps/<domain>/views/*.py) ]         <-- HTTP routing, RBAC & DRF Serializer validation ONLY
                             |
                             v
       [ Services (apps/<domain>/services/*.py) ]     <-- Pure Python transactional business logic (atomic)
                             |
                             v
        [ Models (apps/<domain>/models/*.py) ]        <-- Schema, TenantModel & HistoricalRecords()
```

1. **Zero Business Logic in Views:** Views validate inputs via `TenantModelSerializer`, enforce RBAC (`IsCompanyOrGlobalAdmin` / Two-Person SoD), invoke a Service method, and serialize the response.
2. **Atomic Services:** Multi-write service operations are wrapped in `django.db.transaction.atomic()`, while external network I/O (connector syncs, Jira/SaaS API calls) executes outside open DB locks.
3. **`<= 250` LOC Module Cap:** Every Python file under `backend/apps/` and `backend/config/` (excluding migrations) is capped at **250 lines** (`test_all_backend_python_modules_under_250_lines`). Complex domains are decomposed into focused collaborators (e.g., `salesforce.py` + `salesforce_discovery.py` + `salesforce_clone_service.py`, `zoom.py` + `zoom_phone.py`).

---

## 3. Zero-Trust Tenant Isolation & Appliance Authentication

### A. Multi-Tenant Isolation (`TenantModel` & `TenantModelSerializer`)
- Every tenant-scoped model inherits from `TenantModel` (`apps/core/models.py`), whose default `TenantManager` filters queries by the active thread-local `organization_id` set in `TenantMiddleware`.
- If no `organization_id` is active, `TenantManager` fails closed (`.none()`).
- `TenantModelSerializer` pins `organization_id` as `read_only` and restricts all relational ForeignKey querysets to the caller's tenant, preventing cross-tenant IDOR/BOLA injection.
- Row-level authorization via `django-guardian` (`TenantMixin`) further scopes analyst campaign visibility where configured.

### B. Self-Contained Appliance Auth (`OIDC + TOTP + HttpOnly Cookies`)
- **Built-in RFC 6238 TOTP MFA (`apps/users/services/totp_service.py`):** Encrypted per-user TOTP secrets with step-replay protection (`totp_last_used_step`).
- **3-Variable OIDC Discovery SSO (`apps/users/services/oidc_service.py`):** Setting `OIDC_ISSUER_URL`, `OIDC_CLIENT_ID`, and `OIDC_CLIENT_SECRET` auto-discovers authorization, token, and JWKS endpoints (`RS256`/`ES256`) for Google Workspace, Okta, or Entra ID without extra containers.
- **`HttpOnly` Refresh Cookies:** Short-lived access JWTs paired with rotated, blacklisted refresh tokens stored in `HttpOnly; SameSite=Lax` cookies (`ohlad_refresh`).

---

## 4. Polymorphic Connector & Specialty Provisioning Framework

Every integration extends `BaseConnector` (`apps/systems/services/connectors/base.py`) and communicates exclusively through `SafeHTTPSession` (`apps/core/security/http_client.py`), which pins resolved public IPs, blocks RFC1918/loopback/cloud-metadata ranges (SSRF defense), and disables blind redirects.

### A. Provisioning & Revocation Strategies
1. **`DIRECT` Native Connectors (17 Bidirectional Types):**
   - **Cloud & Infra:** `GOOGLE_WORKSPACE` (Users, Groups & Custom Directory Aliases), `AZURE_AD`, `AWS`, `GCP`, `CLOUDFLARE` (Account + Zero Trust seats).
   - **Engineering, Collaboration & AI:** `ATLASSIAN` (Atlassian Admin Organizations `/admin/v1/orgs/{org_id}` + `/admin/v2` directory groups, product seats & org-wide `suspend-access` / `restore-access`), `GITHUB`, `GITLAB` (SaaS Groups & Self-Managed `10..50` access levels), `CLAUDE` (Anthropic Admin `/v1/organizations` Users, Invites & Workspaces), `SLACK`.
   - **Revenue & GTM:** `GONG` (`/v2/users`, `/v2/workspaces` & `/v2/permission-profile` sync + SCIM v2 `/scim/v2/Users` seat provisioning/deactivation), `SALESFORCE`, `ZOOM`, `HEYMARKET` (HS256 JWT minting + Shared Inboxes), `CHILIPIPER` (Fire Edge Workspaces, Teams & `/users/copy`).
   - **Declarative & Standards:** `SCIM` (SCIM 2.0) and `CUSTOM_REST` (`DeclarativeRESTConnector` generated in `<2s` by `ConnectorGeneratorService`).
2. **`IDP_MAPPED` Group Delegation:** Grants or revokes downstream SSO app access by mutating mapped Google Workspace or Entra ID groups without storing downstream app admin keys.
3. **Honest ITSM Escalation + Closed-Loop Verification (`TicketRemediationTracker`) & Slack HITL Disconnected Apps:**
   - Connectors without write credentials (`AMPLITUDE`, read-only `GONG` keys, `S3_CSV`, `DISCONNECTED`) never return fake `"success"`. They return `"manual_required"`, opening a tracked **Jira REST v3** or **ServiceNow** ticket.
   - For **`DISCONNECTED` / manually reviewed apps**, `SystemSyncService` posts an automated Slack thread to the app owner (`system_owner_slack_id` / `system_owner_email`), accepts CSV, screenshot, or text-block replies, flags stale screenshots, stages extracted users in `ExtractionVerification` for Analyst confirmation, and sends 24h thread reminders (escalating to Security after 3 unanswered reminders).
   - When a Jira remediation ticket closes (via HMAC-verified `POST /api/webhooks/jira/<system_id>/` or 300-second Celery Beat polling), `TicketRemediationTracker` runs a live connector re-sync (**"Trust, then Verify"**): if the entitlement still exists, Ohlad keeps remediation open, raises a `HIGH` `DriftAlert`, and posts a warning comment back to Jira.
4. **Full-Snapshot Upstream Deletion Pruning:** Full-snapshot connectors automatically deactivate `SystemUser` records and prune `SystemAccess` edges removed upstream, while preserving push-only `HRIS_CSV` and `DISCONNECTED` inventories.

### B. Specialty Lifecycle Engines
- **Salesforce User Cloning & Dynamic Discovery (`salesforce_discovery.py` + `salesforce_clone_service.py`):** Dynamically queries `/sobjects` and `/sobjects/User/describe` to discover org-enabled SObjects and custom `__c` User fields, then previews (`dry_run=True`) or executes (`dry_run=False`) cloning in strict Salesforce dependency order:
  `User (Profile/Role/Flags/__c)` $\rightarrow$ `PermissionSetLicenseAssign` $\rightarrow$ `UserPackageLicense` $\rightarrow$ `PermissionSetGroupAssignment` $\rightarrow$ `PermissionSetAssignment` $\rightarrow$ `GroupMember` $\rightarrow$ `UserTerritory2Association`. Supports `clone:<source_email>` in `BIRTHRIGHT` JML policies.
- **Zoom Phone Pool Lifecycle (`zoom_phone.py`):** Provisions Zoom users, enables Zoom Phone + calling plans, selects an unassigned DID (`GET /v2/phone/numbers?type=unassigned`) matching `site_id` / `preferred_area_code`, assigns it (`POST /v2/phone/users/{id}/phone_numbers`), and reclaims DIDs back to the pool (`DELETE`) prior to user deactivation on offboarding.
- **Custom Google Workspace Alias Workflow + HTML Signature Machine Stub (`google_workspace.py`, `gws_actions.py`, `gws_alias_signature_service.py`):** Exposes live Google Admin Directory `users().aliases().list/insert/delete` via `/api/systems/{id}/workspace_aliases/` and `alias:<email>` JML policies, paired with sanitized HTML signature template management and staged Gmail `users.settings.sendAs` payloads.

---

## 5. Immutable Cryptographic Audit Ledger & Vault Rotation

1. **SHA-256 Hash Chain (`AuditLog`):** Every state mutation acquires a per-tenant lock (`SELECT ... FOR UPDATE`), hashes `(timestamp, actor_id, event_type, target_resource, outcome, metadata, previous_hash)` with SHA-256, and stores `entry_hash`. Verifiable anytime via `/api/auditlogs/verify/` or `ohlad verify --ledger-integrity`.
2. **Historical Tables:** Every model registers `HistoricalRecords()` (`django-simple-history`), excluding raw `credentials` secrets.
3. **Zero-Downtime Key Rotation (`MultiFernet`):** `FIELD_ENCRYPTION_KEY` supports comma-separated `MultiFernet` keys and atomic re-encryption via `python manage.py rotate_encryption_key`.

---

## 6. Distributed Background Workers (Celery + Redis)

- `process_schedules`: Launches scheduled access review campaigns per tenant.
- `auto_expire_access_grants` (every `60s`): Revokes expired Slack JIT `TemporalAccessGrant` sessions and escalates failures to Critical ITSM tickets.
- `reconcile_open_remediation_tickets` (every `300s`): Polls open Jira remediation tickets and runs post-ticket verification syncs.
- `sweep_expired_exception_approvals` & `send_pending_sync_reminders`: Enforces time-bounded review exceptions and nudges owners of pending `DISCONNECTED` system uploads.
