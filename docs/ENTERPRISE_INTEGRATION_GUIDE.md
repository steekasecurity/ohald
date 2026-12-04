# Enterprise Integration Guide: OIDC SSO, TOTP MFA & Secrets Vault

This guide covers federated Single Sign-On (OIDC), built-in TOTP Multi-Factor Authentication, Fernet key rotation, and cloud KMS/Secrets Manager integration for **Ohlad** (aligned with SOC 2 CC6.1 & CC6.3).

---

## 1. Zero-Extra-Infra OIDC Single Sign-On (3 Environment Variables)

Ohlad includes a native OpenID Connect (OIDC) Discovery + JWKS (`RS256` / `ES256`) client in `apps/users/services/oidc_service.py` — no Keycloak or external sidecar required.

### A. Configure Google Workspace, Okta, or Microsoft Entra ID
1. Create a Web OIDC client in your Identity Provider.
2. Set the **Authorized Redirect URI** to:
   ```text
   https://your-ohlad-domain.com/api/auth/oidc/callback/
   ```
   *(For local Docker evaluation: `http://localhost:8080/api/auth/oidc/callback/`)*
3. Add three variables to `.env` or `deploy/.env.prod`:
   ```env
   OIDC_ISSUER_URL=https://accounts.google.com          # or https://<org>.okta.com / https://login.microsoftonline.com/<tenant>/v2.0
   OIDC_CLIENT_ID=your-oidc-client-id
   OIDC_CLIENT_SECRET=your-oidc-client-secret

   # Optional hardening once OIDC login is verified:
   AUTH_PASSWORD_LOGIN_ENABLED=False
   ```
4. The Analyst Web Console (`/login`) queries `GET /api/auth/config/` automatically and renders **Sign in with SSO**, storing the session refresh token in an `HttpOnly` cookie (`ohlad_refresh`).

### B. Built-In RFC 6238 TOTP MFA (Local Appliance Accounts)
When local password login is enabled, analysts and admins can enroll hardware/software TOTP authenticators (1Password, Google Authenticator, Authy) directly on `/profile`:
- `POST /api/users/totp_setup/` — Generates an encrypted per-user Base32 secret & `otpauth://` URI.
- `POST /api/users/totp_verify/` — Confirms the 6-digit code and activates MFA.
- `POST /api/auth/login/mfa/` — Completes step-up MFA login with strict time-step replay protection.

---

## 2. Fernet Vault Encryption & Zero-Downtime Key Rotation

All connector secrets (`System.credentials`) and user `totp_secret` values are encrypted at rest using `FIELD_ENCRYPTION_KEY` (`MultiFernet` compatible) and masked (`write_only=True`) across all API responses and `HistoricalRecords`.

To rotate `FIELD_ENCRYPTION_KEY` without downtime:
1. Generate a new 32-byte URL-safe base64 Fernet key.
2. Run the atomic re-encryption management command:
   ```bash
   docker compose exec backend python manage.py rotate_encryption_key --old-key "$OLD_KEY" --new-key "$NEW_KEY"
   ```
3. Update `FIELD_ENCRYPTION_KEY=$NEW_KEY` in your secrets manager and restart the `backend` and `celery-worker` containers.

---

## 3. Cloud Secrets Manager Integration (Optional)

For cloud-hosted deployments that avoid `.env` files on disk, Ohlad supports dynamic secret retrieval at startup via `SecretsManager`:

### A. AWS Secrets Manager (IRSA / ECS Task Role)
```env
KMS_TYPE=AWS
USE_AWS_SECRETS_MANAGER=True
AWS_REGION=us-east-1
```
Bind an IAM Role for Service Accounts (IRSA) or ECS Task Role granting `secretsmanager:GetSecretValue` on your Ohlad secret ARN (note: Ohlad's AWS connector explicitly ignores ambient instance roles unless `allow_ambient_credentials=True` is set by a Global Admin, preventing SSRF/confused-deputy credential theft).

### B. Google Cloud Secret Manager (Workload Identity)
```env
KMS_TYPE=GCP
GCP_PROJECT_ID=your-gcp-project-id
```
Grant `roles/secretmanager.secretAccessor` to the workload's GCP Service Account.
