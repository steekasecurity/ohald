# Least-Privilege Connector Permissions Matrix

Hand this sheet to your Cloud, IT, or SaaS admins when connecting systems to Ohlad. Every connector can start in **Read-Only Mode** for access reviews before you turn on **Write Actions** for onboarding or offboarding.

Ready-to-run Terraform samples live in [`infra/terraform-examples/connectors/`](../infra/terraform-examples/connectors/).

| System | Auth Method | Read-Only Scopes (Access Reviews) | Optional Write Scopes (Onboarding & Offboarding) |
| :--- | :--- | :--- | :--- |
| **Google Workspace** | Service Account + Domain-Wide Delegation | `admin.directory.user.readonly`, `admin.directory.group.readonly`, `admin.directory.group.member.readonly` | `admin.directory.user`, `admin.directory.user.alias`, `admin.directory.group`, `admin.directory.group.member` |
| **Microsoft Entra ID** | App Registration (`client_id`, `client_secret`, `tenant_id`) | `User.Read.All`, `Group.Read.All`, `GroupMember.Read.All` (Application) | `User.ReadWrite.All` or `User.EnableDisableAccount.All`, `GroupMember.ReadWrite.All` |
| **AWS IAM** | Dedicated IAM User Keys (`infra/terraform-examples/connectors/aws-iam/`) | `sts:GetCallerIdentity`, `iam:List*`, `iam:Get*`, `organizations:ListAccounts` | `iam:AddUserToGroup`, `iam:RemoveUserFromGroup`, `iam:AttachUserPolicy`, `iam:DetachUserPolicy`, `iam:UpdateAccessKey`, `iam:DeleteLoginProfile` |
| **Google Cloud (GCP)** | Service Account JSON (`infra/terraform-examples/connectors/gcp-iam/`) | `resourcemanager.projects.get`, `resourcemanager.projects.getIamPolicy`, `iam.serviceAccounts.list` | `resourcemanager.projects.setIamPolicy` |
| **Cloudflare** | Scoped Account API Token (`infra/terraform-examples/connectors/cloudflare-token/`) | `Account Settings:Read`, `Zero Trust:Read` | `Account Members:Edit`, `Access: Organizations, Identity Providers, and Groups:Edit` |
| **GitHub** | Org Fine-Grained or Classic Token | `read:org`, `Members: Read-only` | `admin:org` or `Members: Read and write` |
| **GitLab** | Group Access Token (`glpat-...`) | `read_api` (Reporter or Maintainer role on Group) | `api` (Owner role on Group to add/remove members) |
| **Atlassian Admin (Org)** | Atlassian Org Admin API Key + `org_id` | Org Directory Read (`users`, `groups`) | Org Admin `suspend-access`, `restore-access`, and directory group write |
| **Salesforce** | Connected App OAuth (`client_id`, `client_secret`, `refresh_token`) | `api`, `refresh_token` + Profile with `View Setup and Configuration` | `Manage Internal Users` (required to clone users, assign Permission Sets, or deactivate leavers) |
| **Zoom & Zoom Phone** | Server-to-Server OAuth (`account_id`, `client_id`, `client_secret`) | `user:read:admin`, `group:read:admin`, `phone:read:admin` | `user:write:admin`, `group:write:admin`, `phone:write:admin` (auto-assigns and reclaims Phone DIDs) |
| **Gong** | Basic API Key + Optional SCIM Bearer Token | Gong API Key (`users:read`, `workspaces:read`) | Gong SCIM v2 Bearer Token (to create and deactivate seats automatically) |
| **Claude.ai** | Anthropic Admin API Key (`sk-ant-admin...`) | Organization Admin key (`users`, `invites`, `workspaces` read) | Same Admin key (creates invites, adds workspace roles, removes departing users) |
| **Heymarket** | Admin API Secret ID + Secret Key (HS256 JWT) | Team & Inbox Read | Team & Inbox Write (creates users, assigns shared SMS inboxes, removes leavers) |
| **Chili Piper** | Fire Edge API Bearer Token | Workspace & Team Read | User, Workspace & Team Write (clones routing setups and removes departing reps) |
| **Slack** | Bot Token (`docs/slack_app_manifest.json`) | `users:read`, `users:read.email`, `channels:read`, `team:read` | `chat:write`, `files:read` (for Slack reviews); Enterprise Grid SCIM token for full account delete |
| **Jira / ServiceNow** | API Token or Basic Auth | Read issue status (`GET /rest/api/3/issue/{key}`) | Create tickets and post verification comments when an app has no write API |
| **Rippling / Workday CSV** | CSV Upload or CLI (`HRIS_CSV`) | Export columns: `Work Email`, `Full Name`, `Department`, `Job Title`, `Manager Email`, `Employment Status` | N/A (Source of Truth) |
| **Disconnected Apps** | No API Needed (`DISCONNECTED`) | Owner email or Slack channel ID (`system_owner_email` / `system_owner_slack_id`) | Automatically creates and verifies Jira/ServiceNow tickets for removals |
