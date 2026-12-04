# Google Workspace Domain-Wide Delegation Setup for Ohlad

Give this 5-minute checklist to your Google Workspace Super Admin when connecting Google Workspace to Ohlad.

## 1. Create a Service Account in Google Cloud
```bash
gcloud iam service-accounts create ohlad-gws-connector \
  --display-name="Ohlad Google Workspace Connector"
```
Enable the **Admin SDK API** in that Google Cloud project (`gcloud services enable admin.googleapis.com`).

## 2. Authorize Scopes in Google Workspace Admin Console
1. Open **admin.google.com** -> **Security** -> **Access and data control** -> **API controls** -> **Manage Domain Wide Delegation**.
2. Click **Add new** and paste the Service Account's numeric **Client ID**.
3. Choose either **Read-Only Audit Scopes** or **Full Provisioning + Alias Scopes**:

### Option A: Read-Only Access Reviews Only
```text
https://www.googleapis.com/auth/admin.directory.user.readonly,https://www.googleapis.com/auth/admin.directory.group.readonly,https://www.googleapis.com/auth/admin.directory.group.member.readonly
```

### Option B: Onboarding, Offboarding, Groups & Custom Email Aliases
```text
https://www.googleapis.com/auth/admin.directory.user,https://www.googleapis.com/auth/admin.directory.user.alias,https://www.googleapis.com/auth/admin.directory.group,https://www.googleapis.com/auth/admin.directory.group.member
```

## 3. Paste into Ohlad (`/connectors`)
- **Credentials JSON:** `{"service_account_json": { ... }, "webhook_secret": "random-shared-secret"}`
- **Config JSON:** `{"subject_email": "superadmin@yourcompany.com", "domain": "yourcompany.com", "provisioning_strategy": "DIRECT"}`
