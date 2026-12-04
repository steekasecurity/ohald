# Ohlad CLI Capability Descriptor

This document describes the CLI capabilities of the **Ohlad** platform (`packages/cli/`) for Security Analysts and AI agent workflows.

## 1. Authentication & Ledger Verification
- **`auth`**: Authenticates the session (`--email`, `--password`, `--api-url`) or reads `OHLAD_API_TOKEN` / `OHLAD_API_URL` environment variables.
- **`logout`**: Clears stored credentials from the OS keychain or local token file.
- **`verify`**: Lists, approves, or rejects Slack HITL extractions (`ohlad verify [list|approve|reject] [ID]`) or verifies SHA-256 `AuditLog` hash-chain integrity (`ohlad verify --ledger-integrity`).

## 2. System & Account Management
- **`create-system`**: Registers a new system (`--name`, `--type` `SAAS|HRIS|CSV|TICKETING`, `--connector` `AWS|GCP|GOOGLE_WORKSPACE|AZURE_AD|GITHUB|GITLAB|CLOUDFLARE|CLAUDE|HEYMARKET|CHILIPIPER|SALESFORCE|ZOOM|SLACK|ATLASSIAN|AMPLITUDE|GONG|JIRA|SERVICENOW|HRIS_CSV|CUSTOM_REST|SCIM|S3_CSV|DISCONNECTED`, `--credentials-file`).
- **`add-account`**: Registers a sub-account or cloud project within a system (`--system-id`, `--account-id`, `--name`).
- **`list-systems`**: Lists all registered systems, connector types, and sync status.
- **`enable-system`** / **`disable-system`**: Toggles system status between `ACTIVE` and `INACTIVE`.
- **`delete-system`** / **`delete-account`**: Removes a system or sub-account.

## 3. Access Review & Remediation Orchestration
- **`sync`**: Triggers an immediate snapshot sync (with deletion pruning) for `SYSTEM_ID`.
- **`request-slack-sync`**: Sends a Slack thread to a `DISCONNECTED` app's owner to collect CSV, screenshot, or text access evidence (`SYSTEM_ID`).
- **`push`**: Uploads manual CSV entitlement data for a `DISCONNECTED` or `CSV` system.
- **`start-review`**: Launches a full (`ALL_ACCESS`) or privileged-only (`--scope PRIVILEGED_ONLY`) campaign (`ohlad start-review "Name" -s 1 -s 2` or `--name "Name" --system-ids "1,2" --scope PRIVILEGED_ONLY` or `--all`).
- **`progress`** / **`results`** (`--json`) / **`non-responders`**: Inspects campaign progress, findings, and delinquent reviewers.
- **`deprovision`**: Queues or executes Strong-Gate revocations with Two-Person Separation of Duties.
- **`complete-review`** / **`report`**: Finalizes a campaign and downloads compliance reports.
- **`policies`**: Lists or creates `GlobalPolicy` rules (`ohlad policies list` or `ohlad policies create --name ... --type BIRTHRIGHT --mode REQUIRE_APPROVAL`).
- **`ask`**: Queries the security posture summary (`ohlad ask "Who has pending revocations?"`).
- **`configure-org`**: Configures organization name and Slack notification channel.

## 4. Connector Studio, Specialty Provisioning & JML Lifecycle
- **`connector generate`**: Generates an SSRF-safe `ConnectorManifest` from OpenAPI YAML/JSON or sample user JSON (`--name`, `--base-url`, `--auth-type`, `--openapi`, `--sample-json`, `--register`).
- **`connector preview`**: Executes a dry-run preview of a `ConnectorManifest` (`--manifest`, `--credentials`).
- **`connector clone-salesforce`**: Discovers entitlements on a reference Salesforce user (`--source`) and previews or clones (`--execute`) them onto `--target-email`.
- **`connector assign-zoom-phone`**: Selects an unassigned Zoom Phone DID matching `--area-code` / `--site-id` and previews or assigns (`--execute`) it to `--email`.
- **`connector add-gws-alias`**: Previews or executes adding (`--execute`) or removing (`--remove --execute`) a custom Google Workspace alias (`--alias-email`) on `--primary-email`.
- **`import-hris`**: Imports a Rippling, Workday, or BambooHR CSV (`ohlad import-hris <SYSTEM_ID> <CSV_FILE> --preset rippling`) and evaluates Joiner/Mover/Leaver policies.
- **`lifecycle list`** / **`lifecycle execute`**: Lists staged JML actions and executes approved grants or revocations.
