# Getting Started: Your First Access Review in 5 Minutes

This guide walks you from a fresh clone to your first deterministic access review and SOC 2 evidence pack—with **zero external cloud or LLM setup required**.

---

## Step 1: Boot Ohlad (`make quickstart`)

```bash
# Option A: Pre-loaded with realistic enterprise systems, users & findings
make quickstart-demo

# Option B: Clean appliance (then create your admin login)
make quickstart
docker compose exec backend python manage.py createsuperuser
```

Open **`http://localhost:8080`** in your browser.
- If using `quickstart-demo`, sign in with `admin@ohlad.demo` / `OhladDemo!2026` (and `analyst@ohlad.demo` for Two-Person Separation-of-Duties approvals).

---

## Step 2: Connect HRIS Source of Truth & Target Systems

Navigate to **`http://localhost:8080/connectors`**:

1. **Add HRIS Source of Truth:**
   - Click **Add System** $\rightarrow$ choose **HRIS CSV (Rippling/Workday/Agnostic)**, check **System of Truth**, and save.
   - Click **Import CSV** on the card and upload an employee CSV (`email,name,status,department,title`):
     ```csv
     email,name,status,department,title
     alice@corp.example,Alice Smith,Active,Engineering,Staff Engineer
     bob@corp.example,Bob Jones,Terminated,Sales,Account Executive
     ```
2. **Add Target Cloud / SaaS / AI Systems:**
   - Click **Add System** and pick any native preset (**Google Workspace**, **AWS**, **GCP**, **GitHub**, **GitLab**, **Cloudflare**, **Claude.ai**, **Heymarket**, **Chili Piper**, **Salesforce**, **Zoom**, or **Slack**) — or click **Connector Studio** to generate a custom REST connector from an OpenAPI spec or sample JSON payload in `<2s`.

---

## Step 3: Launch an Access Review Campaign

1. Open **`http://localhost:8080/campaigns`** (or run `ohlad start-review --name "Q4 Access Audit" --system-ids "2,3,4"` via CLI).
2. Select your target systems and click **Start Campaign**.
3. Ohlad syncs fresh snapshots from each system (automatically pruning deleted upstream accounts) and evaluates deterministic rules (`$0` LLM token cost by default):
   - **`REVOKE` (`[Terminated]`):** `bob@corp.example` is marked `Terminated` in HRIS but still active in Salesforce or AWS.
   - **`REVOKE` (`[Orphan]`):** `contractor@external.io` holds an active GitHub/Claude.ai seat with no matching HRIS record.
   - **`DOWNGRADE`:** Unused standing admin privileges with `0` write events over 90 days.
   - **`GRANT` / Verified:** Active employees whose entitlements match HRIS & CISO policies.

---

## Step 4: Remediate, Verify & Export Evidence

1. Click **Batch Approve Verified** to certify clean active accounts in one click.
2. Approve `REVOKE` findings to trigger direct API revocation (including Zoom Phone DID reclamation), `IDP_MAPPED` group removal, or closed-loop **Atlassian Jira** ticket creation (**"Trust, then Verify"** re-syncs automatically when the Jira issue closes).
3. Click **Evidence Pack** on the campaign to download your cryptographically stamped PDF + CSV audit ZIP, and verify ledger integrity anytime on **`/audit`** (`Verify SHA-256 Chain`).
