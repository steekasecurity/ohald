# Threat Model: Ohlad Governance Platform

This document outlines the formalized threat model for the **Ohlad** Access Governance & Automated JML Platform, stack-ranking threats by Enterprise Impact and detailing the architectural defenses enforced in code.

---

## 1. Threat Stack Ranking

| Rank | Threat Vector | Description | Likelihood | Impact | Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Connector Vault Exfiltration** | Attacker compromises DB/API responses to steal SaaS/Cloud admin keys (`AWS`, `Salesforce`, `Google Workspace`, `Claude.ai`, `GitLab`). | Medium | **Critical** | Mitigated (`MultiFernet` + `write_only` + KMS) |
| **2** | **Server-Side Request Forgery (SSRF)** | Malicious admin/analyst configures a `CUSTOM_REST`, `SCIM`, `GITLAB`, or `JIRA` base URL targeting `169.254.169.254` or RFC1918 internal services. | Medium | **Critical** | Mitigated (`SafeHTTPSession` DNS/IP Pinning) |
| **3** | **Mass-Revocation / Confused Deputy Outage** | Misconfigured HRIS CSV or rogue policy attempts to revoke `>= 10%` of active employees or allows self-approval of admin grants. | Low | **Critical** | Mitigated (Shadow `DRY_RUN`, Two-Person SoD, 10% Circuit Breaker) |
| **4** | **Cross-Tenant Data Leakage (IDOR/BOLA)** | API request from `Organization A` attempts to read or mutate `System`, `Campaign`, or `Recommendation` rows in `Organization B`. | Low | **Critical** | Mitigated (`TenantMiddleware` + `TenantModelSerializer`) |
| **5** | **Unfulfilled ITSM Ticket Closure ("Audit Theater")** | IT marks a Jira offboarding ticket `Done` without actually removing the user from the target SaaS system. | High | **High** | Mitigated (`TicketRemediationTracker` Re-Sync + `DriftAlert`) |
| **6** | **Audit Trail Tampering** | Privileged DB insider edits or deletes historical `AuditLog` records prior to a SOC 2 audit. | Low | **High** | Mitigated (SHA-256 Hash-Chained Ledger + `HistoricalRecords`) |
| **7** | **Appliance Session Hijack / XSS in Signatures** | Stolen refresh token or malicious `<script>` payload injected into HTML email signature templates. | Medium | **Medium** | Mitigated (OIDC/TOTP MFA, `HttpOnly` Cookies, HTML Sanitizer + Sandboxed `iframe`) |

---

## 2. Defensive Countermeasures

### 2.1 Encrypted Secrets Vault & Ambient Credential Blocking
- `System.credentials` and user `totp_secret` fields are encrypted at rest with `FIELD_ENCRYPTION_KEY` (`MultiFernet` zero-downtime key rotation via `manage.py rotate_encryption_key`), excluded from `HistoricalRecords`, and strictly `write_only=True` in DRF serializers.
- Cloud connectors block ambient host/pod IAM role fallback unless explicitly authorized (`allow_ambient_credentials`), preventing confused-deputy exfiltration of appliance host roles.

### 2.2 Unified SSRF-Hardened Outbound HTTP (`SafeHTTPSession`)
- Outbound connector calls (`DeclarativeRESTConnector`, `SCIM`, `Salesforce`, `Zoom`, `Heymarket`, `ChiliPiper`, `Claude`, `GitLab`, `Cloudflare`, `Jira`, `OIDCService`) route through `SafeHTTPSession`, which resolves DNS prior to connection, rejects loopback/link-local/RFC1918/metadata IPs, and sets `allow_redirects=False`.

### 2.3 Two-Person Separation of Duties & 10% Blast-Radius Circuit Breaker
- Policies default to `DRY_RUN` Shadow Mode.
- `DeprovisioningService`, `LifecycleActionViewSet`, and Slack JIT `TemporalAccessGrant` enforce **Two-Person Separation of Duties** (requesters/initiators cannot self-approve) and automatically lock mass revocations exceeding **10% of active organization users**.

### 2.4 Closed-Loop "Trust, Then Verify" Remediation
- When an Atlassian Jira ticket closes, `TicketRemediationTracker` triggers a fresh sync of the exact `Recommendation.system`. If the access record still exists upstream, Ohlad keeps the item open, creates a `HIGH` `DriftAlert`, and comments back on the Jira issue.

### 2.5 HTML Signature Sanitization & Sandboxed Preview
- `GWSAliasSignatureService` strips executable tags (`<script>`, `<iframe>`, `<object>`, `<embed>`), inline `on*=` event attributes, and `javascript:`/`vbscript:` URIs on ingest, and the Web Console previews HTML strictly inside `<iframe sandbox="" />`.
