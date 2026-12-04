# Agent & MCP Tool-Call Guide for Ohlad

This guide shows how AI copilots (Claude Desktop, Cursor, Gemini CLI) can interact with Ohlad using either the **MCP Server (`ohlad-mcp`)** or the **Terminal CLI (`ohlad`)**.

## 1. Option A: Native MCP Server (`ohlad-mcp`)
Add `ohlad-mcp` to your MCP client configuration:

```json
{
  "mcpServers": {
    "ohlad": {
      "command": "ohlad-mcp",
      "env": {
        "OHLAD_API_URL": "http://localhost:8000",
        "OHLAD_API_TOKEN": "<your-jwt-token>"
      }
    }
  }
}
```

Key MCP tools exposed (all write tools default to `dry_run=true`):
- `start_access_review(name, system_ids, review_scope="PRIVILEGED_ONLY")`
- `get_user_access(email)`
- `check_policy_violations(system_id)`
- `verify_audit_ledger()`
- `list_lifecycle_actions()` and `reconcile_remediation_tickets()`
- `clone_salesforce_user(system_id, source_user, target_email, dry_run=True)`
- `assign_zoom_phone(system_id, user_email, preferred_area_code="415", dry_run=True)`
- `manage_workspace_alias(system_id, primary_email, alias_email, action="add", dry_run=True)`

## 2. Option B: Terminal CLI (`ohlad`)

### List Connected Systems & Sync
```bash
ohlad list-systems
ohlad sync 1 && ohlad sync 2
```

### Start a Full or Privileged-Only Access Review
```bash
ohlad start-review "Q4 Production Review" --system-ids "1,2,3"
ohlad start-review "Weekly Admin Check" --all --scope PRIVILEGED_ONLY
```

### Fetch Structured Findings as JSON
```bash
ohlad results 1 --json
ohlad non-responders --campaign 1
```

### Verify Audit Ledger Integrity
```bash
ohlad verify --ledger-integrity
```

## 3. Keeping `AGENT_CONTEXT.md` Synchronized
```bash
make sync-docs
pytest backend/tests/unit/test_tenant_isolation.py
```
