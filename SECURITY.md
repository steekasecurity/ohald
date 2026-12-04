# Security Policy

## 1. Our Commitment
**Steeka Security** takes the security of Ohlad, its connectors, and your organization's identity data seriously. We review and address reported security issues quickly and transparently.

---

## 2. Reporting a Vulnerability
Please do **NOT** open a public issue for security vulnerabilities.

Report security findings privately to the maintainer:
- **Email:** [paul@steekasecurity.com](mailto:paul@steekasecurity.com)
- **GitHub Private Vulnerability Reporting:** Open a private security advisory on `https://github.com/steekasecurity/ohlad/security/advisories/new`.

### What to Include
- A short description of the issue and the affected file or endpoint.
- Steps or a sample request to reproduce it.
- Potential impact (such as cross-tenant access, RBAC or SoD bypass, SSRF, webhook spoofing, or secret exposure).

---

## 3. Response Targets
1. **Acknowledgment:** Within **48 hours**.
2. **Triage & Validation:** Within **5 business days**.
3. **Fix & Release:** Within **30 days** for Critical/High issues and **60 days** for Medium/Low issues.

---

## 4. Scope & Safe Harbor

### In-Scope
- Core Django/DRF backend (`backend/`), OIDC/TOTP authentication, tenant isolation, and RBAC/SoD gates.
- Analyst Web Console (`frontend/`), CLI (`packages/cli/`), and MCP Server (`packages/mcp-server/`).
- Outbound connector SSRF protections (`SafeHTTPSession`), `MultiFernet` credential encryption, HTML signature sanitization, and SHA-256 `AuditLog` hash-chain verification.
- Inbound Slack, Teams, Jira, and Google Workspace webhook signature checks.

### Out-of-Scope
- Third-party SaaS or cloud infrastructure outside this repository.
- Placeholder values in local `.env.example` or `scripts/demo/` fixtures.

### Safe Harbor
Good-faith security research that follows this policy without accessing or modifying third-party production data is welcomed and authorized under Safe Harbor.
