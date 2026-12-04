# Ohlad Production Deployment & Operations Guide

Ohlad is designed to deploy effortlessly as a **self-contained 6-container Linux Docker VM appliance** for 1–1,000 person teams, while remaining 100% stateless at the web/worker tiers for horizontal cloud scaling (ECS / Kubernetes).

---

## 1. Deployment Topologies

### Option A: 60-Second Self-Hosted Docker Appliance (Recommended for 1–1,000 Employees)

```bash
# Local evaluation or internal VM quickstart (auto-generates chmod-600 .env secrets)
make quickstart

# Hardened Linux VM production stack (Nginx TLS/SPA proxy, Gunicorn, Celery Worker + Beat, Postgres, Redis)
cp deploy/.env.prod.example deploy/.env.prod
# Populate SECRET_KEY, FIELD_ENCRYPTION_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS
docker compose -f deploy/docker-compose.prod.yml --env-file deploy/.env.prod up -d --build
```

**6-Container Appliance Footprint (Zero Extra Infrastructure Required):**
1. `frontend` — Non-root Nginx container serving the React Analyst Web Console (`:8080`) and proxying `/api/` with strict `CSP`, `X-Frame-Options`, and `X-Forwarded-For` headers.
2. `backend` — Gunicorn WSGI workers serving Django 5 / DRF REST API & OpenAPI schema (`:8000`).
3. `celery-worker` — Executes connector syncs, Salesforce user cloning, Zoom Phone provisioning, JML lifecycle actions, and Jira ticket creation outside HTTP request threads.
4. `celery-beat` — Runs 60-second JIT grant expiry, 300-second Jira ticket verification, scheduled campaigns, and time-bounded exception sweeps.
5. `db` — PostgreSQL 16 persistent state, `HistoricalRecords`, and SHA-256 `AuditLog` hash chain.
6. `redis` — Password-authenticated Redis 7 broker and rate-limit cache.

### Option B: Cloud-Native Horizontal Scaling (AWS ECS / GCP Cloud Run / Kubernetes)

```text
                  [ TLS 1.3 Load Balancer / Ingress ]
                                  |
         +------------------------+------------------------+
         |                                                 |
         v                                                 v
  [ Stateless Web/API Pods ]                        [ Celery Worker Pods ]
  - Gunicorn + Nginx SPA                            - Connector syncs & JML execution
  - Probes: /api/health/live/ & /ready/             - JIT expiry & Jira verification
         |                                                 |
         +------------------------+------------------------+
                                  |
         +------------------------+------------------------+
         |                                                 |
         v                                                 v
[ Managed PostgreSQL (Multi-AZ) ]                 [ Managed Redis (TLS + Auth) ]
```

---

## 2. Health Probes, Authentication & Key Rotation

### A. Liveness & Readiness Endpoints
- **Liveness:** `GET /api/health/live/` $\rightarrow$ `200 OK` (`{"status": "alive"}`)
- **Readiness:** `GET /api/health/ready/` $\rightarrow$ `200 OK` (verifies live PostgreSQL query + Redis `PING`; returns `503` if degraded)

### B. Appliance Authentication (TOTP MFA + Optional 3-Var OIDC SSO)
- **Built-in Local Auth + TOTP:** Analysts can enroll RFC 6238 TOTP MFA immediately at `/profile` with zero external IdP configuration.
- **Enterprise OIDC SSO:** Add three variables to `.env` / `deploy/.env.prod` to enable "Sign in with SSO":
  ```env
  OIDC_ISSUER_URL=https://accounts.google.com   # or https://<org>.okta.com
  OIDC_CLIENT_ID=your-oidc-client-id
  OIDC_CLIENT_SECRET=your-oidc-client-secret
  # Optional once SSO is verified:
  AUTH_PASSWORD_LOGIN_ENABLED=False
  ```

### C. Zero-Downtime `FIELD_ENCRYPTION_KEY` Rotation
Ohlad supports `MultiFernet` comma-separated key rings (`FIELD_ENCRYPTION_KEY=NEW_KEY,OLD_KEY`) so encrypted `System.credentials` and user `totp_secret` values can be rotated safely:
```bash
# Dry-run key rotation check
docker compose exec backend python manage.py rotate_encryption_key --old-key "$OLD_KEY" --new-key "$NEW_KEY" --dry-run

# Atomic database re-encryption
docker compose exec backend python manage.py rotate_encryption_key --old-key "$OLD_KEY" --new-key "$NEW_KEY"
```

---

## 3. Production Hardening & Observability

### A. SIEM-Compatible Structured JSON Logging
When `DEBUG=False`, Ohlad outputs structured JSON logs ready for Datadog, Splunk, CloudWatch, or Loki:
```json
{"asctime": "2026-11-19 12:00:00", "levelname": "INFO", "name": "apps.reviews.tasks", "lineno": 42, "message": "Reconciled closed Jira remediation tickets."}
```

### B. Reverse Proxy & Webhook Ingress
- Set `SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')`, `ALLOWED_HOSTS`, and `CSRF_TRUSTED_ORIGINS`.
- Expose these two cryptographically verified inbound webhook routes if using real-time push automation:
  - `POST /api/webhooks/identity/<system_id>/` (Google Workspace `X-Goog-Channel-Token` or IdP `X-Ohlad-Signature` HMAC-SHA256)
  - `POST /api/webhooks/jira/<system_id>/` (Atlassian Jira `X-Hub-Signature` / `X-Ohlad-Signature` HMAC-SHA256)

### C. Automated PostgreSQL Backups
Use `deploy/scripts/backup_postgres.sh` via cron or systemd timer to ship encrypted `pg_dump` snapshots to off-host object storage, and verify ledger non-repudiation via `GET /api/auditlogs/verify/` or `ohlad verify --ledger-integrity`.
