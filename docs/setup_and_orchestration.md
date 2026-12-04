# Ohlad Setup & Orchestration Guide

This guide provides the end-to-end procedure for setting up **Ohlad** locally or via Docker, configuring connectors, and orchestrating access governance via CLI and MCP.

## 1. Prerequisites
- **Docker & Docker Compose** (recommended 1-command appliance setup)
- **Python 3.12+** & **Node.js 20+** (for local host development)

## 2. Quickest Setup (`make quickstart`)
```bash
make quickstart        # Generates chmod-600 .env secrets & starts all 6 containers
# OR with pre-seeded Acme Corp Demo data:
make quickstart-demo
```
- **Analyst Web Console:** `http://localhost:8080`
- **Backend API & Swagger Docs:** `http://localhost:8000/api/docs/`
- **Health Probes:** `http://localhost:8000/api/health/live/` & `/api/health/ready/`

## 3. Environment Configuration (`backend/.env` or root `.env`)
```env
# Core Django & Appliance Security
SECRET_KEY='your-secure-secret-key'
FIELD_ENCRYPTION_KEY='your-32-byte-base64-fernet-key'
DEBUG=False
ALLOWED_HOSTS=localhost,127.0.0.1,backend
CORS_ALLOWED_ORIGINS=http://localhost:8080
CSRF_TRUSTED_ORIGINS=http://localhost:8080

# Database & Redis
DATABASE_URL=postgresql://ohlad:password@db:5432/ohlad
REDIS_URL=redis://:password@redis:6379/0

# Optional 3-Variable Enterprise OIDC SSO (Google Workspace, Okta, Entra ID)
OIDC_ISSUER_URL=''
OIDC_CLIENT_ID=''
OIDC_CLIENT_SECRET=''
AUTH_PASSWORD_LOGIN_ENABLED=True

# AI ('none' for 100% deterministic $0-token mode, or 'gemini' for Vertex AI)
AI_PROVIDER=none
VERTEX_PROJECT_ID=''
VERTEX_LOCATION='us-central1'
VERTEX_MODEL_NAME='gemini-2.5-flash'
```

## 4. Local Host Development (Without Docker)
```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -e ../packages/cli -e ../packages/mcp-server
python manage.py migrate
python manage.py runserver

# Frontend (separate terminal)
cd frontend
npm install && npm run dev
```

## 5. CLI & Specialty Provisioning Usage
```bash
ohlad auth --email admin@ohlad.demo

# Register connectors without leaking secrets to shell history
ohlad create-system --name "Claude Enterprise" --type SAAS --connector CLAUDE --credentials-file ./claude-admin.json
ohlad create-system --name "GitLab SaaS" --type SAAS --connector GITLAB --credentials-file ./gitlab.json

# Clone a Salesforce user's full profile + dynamically discovered entitlements
ohlad connector clone-salesforce --system-id 4 --source rep@corp.example --target-email newhire@corp.example --execute

# Provision Zoom Phone & auto-assign an unassigned DID in area code 415
ohlad connector assign-zoom-phone --system-id 5 --email newhire@corp.example --area-code 415 --execute

# Add a custom Google Workspace alias onto a primary account
ohlad connector add-gws-alias --system-id 2 --primary-email alice@corp.example --alias-email press@corp.example --execute

# Sync & launch an access review
ohlad sync 4
ohlad start-review --name "Quarterly Access Review" --system-ids "4,5"
ohlad results 1
```

## 6. AI Agent & Documentation Synchronization
Ohlad maintains an auto-generated machine-readable map of every API endpoint and CLI command in `AGENT_CONTEXT.md` alongside `backend/schema.yml`. Whenever routes, serializers, or CLI commands change, run:
```bash
make sync-docs
make verify
```
