"""Atlassian Cloud & Atlassian Admin Organization Connector."""

import json
import logging
from typing import Any, Dict, Optional
from urllib.parse import quote

from django.utils import timezone

from apps.core.utils.http_safety import safe_http_request
from apps.systems.models import System, SystemUser
from .atlassian_org import AtlassianAdminOrgHelper
from .base import BaseConnector

logger = logging.getLogger(__name__)


class AtlassianConnector(BaseConnector):
    """Synchronizes and governs Atlassian Admin Organizations (`org_id`) and Cloud sites (`cloud_id`)."""

    def __init__(self, system: System) -> None:
        super().__init__(system)
        try:
            self.credentials = json.loads(self.system.credentials or "{}")
        except json.JSONDecodeError:
            logger.error("Invalid JSON credentials for system %s", self.system.name)
            self.credentials = {}
        cfg = self.system.config or {}
        self.org_id: Optional[str] = cfg.get("org_id") or self.credentials.get("org_id")
        self.directory_id: Optional[str] = cfg.get("directory_id") or self.credentials.get("directory_id")
        self.cloud_id: Optional[str] = cfg.get("cloud_id") or self.credentials.get("cloud_id")

    def _get_access_token(self) -> Optional[str]:
        return (
            self.credentials.get("admin_api_key")
            or self.credentials.get("access_token")
            or self.credentials.get("api_token")
        )

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self._get_access_token()}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _validate_credentials(self) -> bool:
        return bool(self._get_access_token() and (self.org_id or self.cloud_id))

    def test_connection(self) -> bool:
        """Verify connectivity against Atlassian Admin Org API or Jira Cloud site API."""
        if not self._validate_credentials():
            return False
        try:
            if self.org_id:
                url = f"https://api.atlassian.com/admin/v1/orgs/{quote(str(self.org_id), safe='')}/users"
                resp = safe_http_request("GET", url, headers=self._headers(), params={"max": 1}, timeout=20)
            else:
                url = f"https://api.atlassian.com/ex/jira/{quote(str(self.cloud_id), safe='')}/rest/api/3/group/picker"
                resp = safe_http_request("GET", url, headers=self._headers(), timeout=20)
            return resp.status_code == 200
        except Exception as exc:
            logger.error("Atlassian connection test failed for %s: %s", self.system.name, exc)
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        if self.org_id:
            return AtlassianAdminOrgHelper(self, safe_http_request).sync_org()
        return self._sync_cloud_site()

    def _sync_cloud_site(self) -> Dict[str, Any]:
        """Backward-compatible Jira/Confluence Cloud site sync using `cloud_id`."""
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        headers = {"Authorization": f"Bearer {self._get_access_token()}", "Accept": "application/json"}
        cid = quote(str(self.cloud_id), safe="")
        start_at, max_results = 0, 50

        while True:
            resp = safe_http_request(
                "GET",
                f"https://api.atlassian.com/ex/jira/{cid}/rest/api/3/users/search",
                headers=headers,
                params={"startAt": start_at, "maxResults": max_results},
                timeout=30,
            )
            resp.raise_for_status()
            users = resp.json()
            if not users:
                break
            for user in users:
                if user.get("accountType") != "atlassian":
                    continue
                self.registry.register_user(
                    system=self.system,
                    account=None,
                    user_id=user["accountId"],
                    name=user.get("displayName") or user["accountId"],
                    email=user.get("emailAddress", ""),
                    status="active" if user.get("active") else "inactive",
                    raw_data={"accountType": user.get("accountType")},
                )
                stats["users_synced"] += 1
            start_at += max_results
            if len(users) < max_results:
                break

        start_at = 0
        while True:
            resp = safe_http_request(
                "GET",
                f"https://api.atlassian.com/ex/jira/{cid}/rest/api/3/group/bulk",
                headers=headers,
                params={"startAt": start_at, "maxResults": max_results},
                timeout=30,
            )
            resp.raise_for_status()
            groups = (resp.json() or {}).get("values", [])
            if not groups:
                break
            for group in groups:
                sys_group = self.registry.register_group(
                    system=self.system,
                    group_id=group.get("groupId") or group["name"],
                    name=group["name"],
                )
                stats["groups_synced"] += 1
                m_resp = safe_http_request(
                    "GET",
                    f"https://api.atlassian.com/ex/jira/{cid}/rest/api/3/group/member",
                    headers=headers,
                    params={"groupname": group["name"], "startAt": 0, "maxResults": max_results},
                    timeout=30,
                )
                m_resp.raise_for_status()
                for member in (m_resp.json() or {}).get("values", []):
                    su = SystemUser.all_objects.filter(system=self.system, user_id=member["accountId"]).first()
                    if su:
                        sys_group.members.add(su)
                        self.registry.register_access(
                            user=su, account=None, resource_type="group", resource_id=group["name"], access_level="member"
                        )
                        stats["access_records_synced"] += 1
            start_at += max_results
            if len(groups) < max_results:
                break

        self.system.last_sync = timezone.now()
        self.system.status = System.SystemStatus.ACTIVE
        self.system.save()
        return stats

    def _resolve_account_id(self, external_id: str) -> str:
        su = (
            SystemUser.all_objects.filter(system=self.system, user_id=external_id).first()
            or SystemUser.all_objects.filter(system=self.system, email__iexact=external_id).first()
        )
        return su.user_id if su else external_id

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Restore suspended Atlassian Org user or grant directory group membership."""
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Atlassian credentials or org_id/cloud_id."}
        ent = (role_or_group or "").strip()
        if ent.lower().startswith("group:"):
            ent = ent.split(":", 1)[1].strip()
        if self.org_id:
            return AtlassianAdminOrgHelper(self, safe_http_request).provision(
                self._resolve_account_id(external_id), ent
            )
        return {"status": "manual_required", "reason": "Configure Atlassian Admin 'org_id' for direct org provisioning."}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Suspend user across the Atlassian Admin Organization or remove directory group access."""
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Atlassian credentials or org_id/cloud_id."}
        ent = (role_or_group or "").strip()
        if ent.lower().startswith("group:"):
            ent = ent.split(":", 1)[1].strip()
        if self.org_id:
            return AtlassianAdminOrgHelper(self, safe_http_request).revoke(
                self._resolve_account_id(external_id), ent
            )
        return {"status": "manual_required", "reason": "Configure Atlassian Admin 'org_id' + 'admin_api_key' to suspend org users."}

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError("Atlassian connector does not support ingestion.")
