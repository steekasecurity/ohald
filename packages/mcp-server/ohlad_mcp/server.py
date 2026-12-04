"""Ohlad Model Context Protocol (MCP) Server for Security & IT Copilots."""

import json
from typing import Any, Dict, List, Optional

from mcp.server.fastmcp import FastMCP
from ohlad.client import OhladClient

mcp = FastMCP("Ohlad Governance")

_SENSITIVE_SUBSTRINGS = ("credentials", "password", "token", "key", "secret", "access_key", "totp")


def get_client() -> OhladClient:
    """Return an authenticated Ohlad API client (via OHLAD_API_TOKEN or keyring)."""
    client = OhladClient()
    if not client.token:
        raise PermissionError(
            "Ohlad CLI is not logged in. Set OHLAD_API_TOKEN or run 'ohlad auth' first."
        )
    return client


def _redact_recursive(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: _redact_recursive(v)
            for k, v in value.items()
            if not any(sk in str(k).lower() for sk in _SENSITIVE_SUBSTRINGS)
        }
    if isinstance(value, list):
        return [_redact_recursive(item) for item in value]
    return value


def _sanitize_finding(finding: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively strip secrets/tokens from `raw_data` and `matching_evidence` before LLM exposure."""
    sanitized = dict(finding)
    if "raw_data" in sanitized:
        sanitized["raw_data"] = _redact_recursive(sanitized["raw_data"])
    if "matching_evidence" in sanitized:
        sanitized["matching_evidence"] = _redact_recursive(sanitized["matching_evidence"])
    return sanitized


@mcp.resource("ohlad://systems")
def list_systems() -> str:
    """List all systems integrated with Ohlad (credentials redacted)."""
    try:
        client = get_client()
        systems = client.get_systems()
        for s in systems:
            if "credentials" in s:
                s["credentials"] = "[REDACTED]"
        return json.dumps(systems, indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.resource("ohlad://active-risks")
def list_active_risks() -> str:
    """List all open REVOKE findings across active campaigns (recursively sanitized)."""
    try:
        client = get_client()
        campaigns = [c for c in client.get_campaigns() if c.get("status") == "ACTIVE"]
        all_risks: List[Dict[str, Any]] = []
        for camp in campaigns:
            for rec in client.get_recommendations(camp["id"]):
                if rec.get("ai_action") == "REVOKE" and rec.get("status") in (
                    None,
                    "PENDING",
                    "APPROVED_AI",
                ):
                    all_risks.append(_sanitize_finding(rec))
        return json.dumps(all_risks, indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def get_user_access(email: str) -> str:
    """Fetch all known system access and review recommendations for a user email."""
    if not email or "@" not in email:
        return "Invalid email address."
    try:
        client = get_client()
        user_access: List[Dict[str, Any]] = []
        for camp in client.get_campaigns():
            for rec in client.get_recommendations(camp["id"]):
                if str(rec.get("user_email", "")).lower() == email.lower():
                    user_access.append(_sanitize_finding(rec))
        return json.dumps(user_access, indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def start_access_review(
    name: str, system_ids: List[int], review_scope: str = "ALL_ACCESS"
) -> str:
    """Start a full (`ALL_ACCESS`) or privileged-only (`PRIVILEGED_ONLY`) access review campaign."""
    try:
        client = get_client()
        return json.dumps(
            client.start_review(name, system_ids, review_scope=review_scope), indent=2
        )
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def list_delinquent_managers(campaign_id: int) -> str:
    """Identify reviewers with outstanding pending decisions for `campaign_id`."""
    if not isinstance(campaign_id, int):
        return "Error: Invalid campaign ID. Must be an integer."
    try:
        client = get_client()
        report = client.get_report(campaign_id)
        return json.dumps(report.get("delinquent_reviewers", []), indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def get_campaign_progress(campaign_id: int) -> str:
    """Return a progress summary of a campaign including pending reviews and Slack syncs."""
    try:
        client = get_client()
        report = client.get_report(campaign_id)
        stats = {
            "name": report["campaign"]["name"],
            "status": report["campaign"]["status"],
            "review_scope": report["campaign"].get("review_scope", "ALL_ACCESS"),
            "total_identities": report["total_identities"],
            "pending_reviews": sum(d["count"] for d in report.get("delinquent_reviewers", [])),
            "incomplete_collections": len(report.get("pending_syncs", [])),
        }
        return json.dumps(stats, indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def check_policy_violations(system_id: int) -> str:
    """Scan a system for active global policies and open pending REVOKE recommendations."""
    try:
        client = get_client()
        systems = client.get_systems()
        target = next((s for s in systems if s["id"] == system_id), None)
        if not target:
            return "System not found."
        policies = [
            p
            for p in client.get_policies()
            if p.get("is_active") and (p.get("target_system") in (None, system_id))
        ]
        violations = []
        for camp in client.get_campaigns():
            if camp.get("status") != "ACTIVE":
                continue
            for rec in client.get_recommendations(camp["id"]):
                ev = rec.get("matching_evidence") or {}
                if (
                    ev.get("system_name") == target["name"]
                    and rec.get("ai_action") == "REVOKE"
                    and rec.get("status") in ("PENDING", "APPROVED_AI")
                ):
                    violations.append(_sanitize_finding(rec))
        return json.dumps(
            {
                "system": target["name"],
                "applicable_policies": policies,
                "open_revoke_findings": violations,
            },
            indent=2,
        )
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def verify_audit_ledger() -> str:
    """Verify cryptographic integrity of the SHA-256 hash-chained AuditLog ledger."""
    try:
        return json.dumps(get_client().verify_audit_ledger(), indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def list_lifecycle_actions() -> str:
    """List Joiner/Mover/Leaver lifecycle provisioning and revocation queue items."""
    try:
        return json.dumps(get_client().get_lifecycle_actions(), indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def reconcile_remediation_tickets() -> str:
    """Poll Jira/ServiceNow tickets and verify downstream account removal."""
    try:
        return json.dumps(get_client().reconcile_tickets(), indent=2)
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def clone_salesforce_user(
    system_id: int, source_user: str, target_email: str, dry_run: bool = True
) -> str:
    """Clone a Salesforce user's Profile, Permission Sets, Queues, and Packages (dry-run by default)."""
    try:
        return json.dumps(
            get_client().clone_salesforce_user(
                system_id=system_id,
                source_user=source_user,
                target_email=target_email,
                dry_run=dry_run,
            ),
            indent=2,
        )
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def assign_zoom_phone(
    system_id: int,
    user_email: str,
    preferred_area_code: Optional[str] = None,
    dry_run: bool = True,
) -> str:
    """Assign an unassigned Zoom Phone DID number to `user_email` (dry-run by default)."""
    try:
        return json.dumps(
            get_client().assign_zoom_phone(
                system_id=system_id,
                user_email=user_email,
                preferred_area_code=preferred_area_code,
                dry_run=dry_run,
            ),
            indent=2,
        )
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def manage_workspace_alias(
    system_id: int,
    primary_email: str,
    alias_email: str,
    action: str = "add",
    dry_run: bool = True,
) -> str:
    """Add or remove a Google Workspace custom email alias (dry-run by default)."""
    try:
        return json.dumps(
            get_client().manage_workspace_alias(
                system_id=system_id,
                primary_email=primary_email,
                alias_email=alias_email,
                action=action,
                dry_run=dry_run,
            ),
            indent=2,
        )
    except Exception as exc:
        return f"Error: {exc}"


@mcp.tool()
def generate_connector(
    system_name: str,
    base_url: Optional[str] = None,
    auth_type: Optional[str] = None,
    openapi_spec_json: Optional[str] = None,
    sample_user_json: Optional[str] = None,
    docs_hint: Optional[str] = None,
    register: bool = False,
) -> str:
    """Generate an SSRF-safe ConnectorManifest for a SaaS application."""
    try:
        result = get_client().generate_connector(
            system_name=system_name,
            base_url=base_url,
            auth_type=auth_type,
            openapi_spec=openapi_spec_json,
            sample_user_json=sample_user_json,
            docs_hint=docs_hint,
            create_system=register,
        )
        return json.dumps(result, indent=2)
    except Exception as exc:
        return f"Error: {exc}"


def main() -> None:
    """CLI entrypoint for `ohlad-mcp`."""
    mcp.run()


if __name__ == "__main__":
    main()
