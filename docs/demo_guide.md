# Ohlad Demo & AI Agent Orchestration Guide

This guide explains how to spin up the **Acme Corp Demo** environment and run human or AI-assisted governance workflows via the Web Console, CLI, and MCP Server.

## 1. Bootstrapping the Demo

```bash
make quickstart-demo   # Boots Docker stack + seeds demo org in one command
# (Or run `make bootstrap-demo` if the stack is already running)
```

- **Web Console:** `http://localhost:8080`
- **Backend API & OpenAPI Docs:** `http://localhost:8000/api/docs/`
- **Admin Login:** `admin@ohlad.demo` / `OhladDemo!2026`
- **Analyst Login (Two-Person SoD):** `analyst@ohlad.demo` / `OhladDemo!2026`

## 2. Human CLI, Specialty Provisioning & Webhook Path

```bash
# Authenticate securely (stores token in OS keyring)
ohlad auth --email admin@ohlad.demo

# Trigger signed Google Workspace Joiner & Leaver webhooks
make simulate-gws-joiner
make simulate-gws-leaver

# Preview Salesforce User Profile Cloning or Zoom Phone DID assignment
ohlad connector clone-salesforce --system-id 5 --source ae@ohlad.demo --target-email newhire@ohlad.demo
ohlad connector assign-zoom-phone --system-id 6 --email newhire@ohlad.demo --area-code 415

# Inspect & execute staged JML lifecycle actions
ohlad lifecycle list
ohlad lifecycle execute 1
```

## 3. AI Agent & MCP Server Path (`ohlad-mcp`)

Ohlad ships both a deterministic context map (`AGENT_CONTEXT.md`) and an installable Model Context Protocol server (`packages/mcp-server/`):

```bash
pip install -e packages/cli -e packages/mcp-server
```

Point any MCP-capable coding/security agent at `AGENT_CONTEXT.md` or `ohlad-mcp` to list systems, generate declarative REST connectors, inspect access review findings, and verify SHA-256 audit ledger integrity—while all destructive revocations remain gated by Two-Person Separation of Duties and 10% blast-radius circuit breakers.

## 4. Deterministic Doc-Sync

Whenever API routes or CLI commands change, regenerate and verify `AGENT_CONTEXT.md` + `backend/schema.yml`:

```bash
make sync-docs
```
