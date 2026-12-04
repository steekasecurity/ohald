"""Salesforce REST v59.0 Connector with SOQL pagination, Entitlement Discovery & User Cloning."""

import json
import logging
from typing import Any, Dict, List, Optional

import requests

from apps.systems.models import System
from .base import BaseConnector
from .manifest import ConnectorManifest
from .oauth_token_exchange import resolve_salesforce_access_token
from .salesforce_discovery import SalesforceEntitlementDiscovery

logger = logging.getLogger(__name__)


class SalesforceConnector(BaseConnector):
    """Synchronizes Salesforce Users, Profiles, PermSets, Queues/Packages & clones profiles."""

    def __init__(self, system: System) -> None:
        super().__init__(system)
        self.instance_url = (self.credentials.get("instance_url") or "").rstrip("/")

    def _get_access_token(self) -> Optional[str]:
        tok = resolve_salesforce_access_token(self.credentials)
        if not self.instance_url and self.credentials.get("instance_url"):
            self.instance_url = str(self.credentials["instance_url"]).rstrip("/")
        return tok

    def _get_headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self._get_access_token()}", "Content-Type": "application/json"}

    @staticmethod
    def _http(method: str, url: str, **kwargs: Any) -> Any:
        ConnectorManifest.validate_safe_url(url, resolve_dns=False)
        kwargs.setdefault("allow_redirects", False)
        return getattr(requests, method)(url, **kwargs)

    @staticmethod
    def _escape_soql(value: str) -> str:
        return value.replace("\\", "\\\\").replace("'", "\\'")

    def _query_all(self, query: str) -> List[Dict[str, Any]]:
        """Execute SOQL query following nextRecordsUrl pages when present."""
        url = f"{self.instance_url}/services/data/v59.0/query/?q={query}"
        records: List[Dict[str, Any]] = []
        for _ in range(50):
            resp = self._http("get", url, headers=self._get_headers(), timeout=30)
            resp.raise_for_status()
            data = resp.json()
            records.extend(data.get("records", []))
            nxt = data.get("nextRecordsUrl")
            if data.get("done", True) or not nxt:
                break
            url = nxt if nxt.startswith("http") else f"{self.instance_url}{nxt}"
        return records

    def test_connection(self) -> bool:
        if not self._get_access_token() or not self.instance_url:
            return False
        try:
            url = f"{self.instance_url}/services/data/v59.0/limits"
            return self._http("get", url, headers=self._get_headers(), timeout=30).status_code == 200
        except Exception as exc:
            logger.error(f"Salesforce connection test failed for {self.system.name}: {exc}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        if not self._get_access_token() or not self.instance_url:
            raise ValueError("Missing access token or instance_url")
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        account = self.registry.register_account(
            system=self.system, account_id=self.instance_url, name=self.system.name
        )
        user_records = self._query_all(
            "SELECT Id, Name, Email, IsActive, LastLoginDate, Profile.Name, UserRole.Name FROM User"
        )
        user_map = {}
        for sf_user in user_records:
            profile_name = (sf_user.get("Profile") or {}).get("Name")
            role_name = (sf_user.get("UserRole") or {}).get("Name")
            sys_user = self.registry.register_user(
                system=self.system,
                account=account,
                user_id=sf_user["Id"],
                name=sf_user["Name"],
                email=sf_user["Email"],
                status="active" if sf_user["IsActive"] else "inactive",
                last_login=sf_user.get("LastLoginDate"),
                raw_data={"profile": profile_name, "user_role": role_name, "sf_id": sf_user["Id"]},
            )
            user_map[sf_user["Id"]] = sys_user
            stats["users_synced"] += 1
            if profile_name:
                self.registry.register_group(
                    system=self.system, group_id=f"profile:{profile_name}", name=f"Profile: {profile_name}", account=account, member=sys_user
                )
                self.registry.register_access(
                    user=sys_user, account=account, resource_type="profile", resource_id=profile_name, access_level="assigned"
                )
                stats["access_records_synced"] += 1

        perm_query = (
            "SELECT Id, AssigneeId, PermissionSet.Id, PermissionSet.Label, PermissionSet.Name "
            "FROM PermissionSetAssignment WHERE IsActive = true"
        )
        perm_resp = self._http("get", f"{self.instance_url}/services/data/v59.0/query/?q={perm_query}", headers=self._get_headers(), timeout=30)
        if perm_resp.status_code == 200:
            entitlements_cache: Dict[str, List[str]] = {}
            for assignment in perm_resp.json().get("records", []):
                sys_user = user_map.get(assignment["AssigneeId"])
                if not sys_user:
                    continue
                perm_id = assignment["PermissionSet"]["Id"]
                perm_name = assignment["PermissionSet"]["Label"] or assignment["PermissionSet"]["Name"]
                if perm_id not in entitlements_cache:
                    entitlements_cache[perm_id] = self._get_permission_set_entitlements(perm_id)
                self.registry.register_group(
                    system=self.system, group_id=f"permset:{perm_id}", name=f"PermSet: {perm_name}", account=account, member=sys_user
                )
                self.registry.register_access(
                    user=sys_user,
                    account=account,
                    resource_type="permission_set",
                    resource_id=perm_name,
                    access_level="assigned",
                    entitlements=entitlements_cache[perm_id],
                    metadata={"permission_set_name": assignment["PermissionSet"]["Name"]},
                )
                stats["access_records_synced"] += 1
                stats["groups_synced"] += 1

        if (self.system.config or {}).get("discover_extended_entitlements", False):
            disc = SalesforceEntitlementDiscovery(self)
            if "GroupMember" in disc.discover_available_sobjects():
                for gm in disc._safe_query(
                    "SELECT GroupId, UserOrGroupId, Group.Name, Group.Type FROM GroupMember WHERE Group.Type IN ('Regular', 'Queue')"
                ):
                    su = user_map.get(gm.get("UserOrGroupId"))
                    if su:
                        grp = gm.get("Group") or {}
                        self.registry.register_access(
                            user=su,
                            account=account,
                            resource_type="queue" if grp.get("Type") == "Queue" else "public_group",
                            resource_id=grp.get("Name") or gm["GroupId"],
                            access_level="member",
                        )
                        stats["access_records_synced"] += 1
        return stats

    def _get_permission_set_entitlements(self, perm_set_id: str) -> List[str]:
        try:
            if not perm_set_id or not all(c.isalnum() for c in perm_set_id):
                return []
            query = (
                "SELECT SobjectType, PermissionsRead, PermissionsCreate, PermissionsEdit, "  # nosec B608
                f"PermissionsDelete FROM ObjectPermissions WHERE ParentId = '{perm_set_id}'"
            )
            resp = self._http("get", f"{self.instance_url}/services/data/v59.0/query/?q={query}", headers=self._get_headers(), timeout=30)
            if resp.status_code != 200:
                return []
            entitlements = []
            for rec in resp.json().get("records", []):
                perms = [
                    lbl
                    for k, lbl in (("PermissionsRead", "Read"), ("PermissionsCreate", "Create"), ("PermissionsEdit", "Edit"), ("PermissionsDelete", "Delete"))
                    if rec.get(k)
                ]
                if perms:
                    entitlements.append(f"{rec['SobjectType']}: {', '.join(perms)}")
            return sorted(entitlements)
        except (StopIteration, Exception) as exc:
            logger.warning(f"Failed to fetch entitlements for permission set {perm_set_id}: {exc}")
            return []

    def _resolve_sf_user_id(self, external_id: str) -> Optional[str]:
        if external_id.startswith("005") and external_id.isalnum():
            return external_id
        escaped = self._escape_soql(external_id)
        recs = self._query_all(f"SELECT Id FROM User WHERE Email = '{escaped}' LIMIT 1")  # nosec B608
        return recs[0]["Id"] if recs else None

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._get_access_token() or not self.instance_url:
            return {"status": "failed", "error": "Missing Salesforce token or instance_url."}
        if (role_or_group or "").strip().lower().startswith("clone:"):
            from ..salesforce_clone_service import SalesforceCloneService

            return SalesforceCloneService(self).clone_user(
                source_user=role_or_group.split(":", 1)[1].strip(), target_email=external_id, dry_run=False
            )
        try:
            uid = self._resolve_sf_user_id(external_id)
            if not uid:
                return {"status": "failed", "error": f"Salesforce user '{external_id}' not found."}
            esc = self._escape_soql(role_or_group.removeprefix("PermSet: ").strip())
            ps = self._query_all(f"SELECT Id FROM PermissionSet WHERE Name = '{esc}' OR Label = '{esc}' LIMIT 1")  # nosec B608
            if not ps:
                return {"status": "manual_required", "error": f"PermissionSet '{esc}' not found."}
            url = f"{self.instance_url}/services/data/v59.0/sobjects/PermissionSetAssignment"
            resp = self._http("post", url, headers=self._get_headers(), json={"AssigneeId": uid, "PermissionSetId": ps[0]["Id"]}, timeout=30)
            if 200 <= resp.status_code < 300:
                return {"status": "success", "user_id": uid, "permission_set_id": ps[0]["Id"]}
            return {"status": "failed", "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._get_access_token() or not self.instance_url:
            return {"status": "failed", "error": "Missing Salesforce token or instance_url."}
        try:
            uid = self._resolve_sf_user_id(external_id)
            if not uid:
                return {"status": "failed", "error": f"Salesforce user '{external_id}' not found."}
            if role_or_group in ("__ACCOUNT__", "member", "Standard Access", ""):
                url = f"{self.instance_url}/services/data/v59.0/sobjects/User/{uid}"
                resp = self._http("patch", url, headers=self._get_headers(), json={"IsActive": False}, timeout=30)
                if 200 <= resp.status_code < 300:
                    return {"status": "success", "action": "user_deactivated", "user_id": uid}
                return {"status": "failed", "error": f"HTTP {resp.status_code}"}
            esc = self._escape_soql(role_or_group.removeprefix("PermSet: ").strip())
            assigns = self._query_all(
                f"SELECT Id FROM PermissionSetAssignment WHERE AssigneeId = '{uid}' "  # nosec B608
                f"AND (PermissionSet.Name = '{esc}' OR PermissionSet.Label = '{esc}') LIMIT 1"
            )
            if not assigns:
                return {"status": "manual_required", "error": f"Assignment '{esc}' not found."}
            url = f"{self.instance_url}/services/data/v59.0/sobjects/PermissionSetAssignment/{assigns[0]['Id']}"
            resp = self._http("delete", url, headers=self._get_headers(), timeout=30)
            if 200 <= resp.status_code < 300:
                return {"status": "success", "assignment_id": assigns[0]["Id"]}
            return {"status": "failed", "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}
