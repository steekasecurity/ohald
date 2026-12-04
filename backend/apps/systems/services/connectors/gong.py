"""Gong.io Revenue Intelligence Connector (REST v2 Sync + SCIM v2 Lifecycle)."""

import json
import logging
from typing import Any, Dict, Optional, Tuple
from urllib.parse import quote

from django.utils import timezone

from apps.core.utils.http_safety import safe_http_request
from apps.systems.models import System, SystemUser
from .base import BaseConnector

logger = logging.getLogger(__name__)


class GongConnector(BaseConnector):
    """Synchronizes Gong users, workspaces, and permission profiles, and governs seats via SCIM v2."""

    def __init__(self, system: System) -> None:
        super().__init__(system)
        try:
            self.credentials = json.loads(self.system.credentials or "{}")
        except json.JSONDecodeError:
            logger.error("Invalid JSON credentials for system %s", self.system.name)
            self.credentials = {}
        cfg = self.system.config or {}
        self.base_url = str(cfg.get("base_url") or "https://api.gong.io").rstrip("/")
        self.scim_base_url = str(cfg.get("scim_base_url") or f"{self.base_url}/scim/v2").rstrip("/")

    def _get_auth(self) -> Tuple[Optional[str], Optional[str]]:
        return (self.credentials.get("access_key"), self.credentials.get("access_key_secret"))

    def _scim_token(self) -> Optional[str]:
        return self.credentials.get("scim_bearer_token") or self.credentials.get("bearer_token")

    def _rest_kwargs(self) -> Dict[str, Any]:
        auth = self._get_auth()
        if auth[0] and auth[1]:
            return {"auth": auth}
        tok = self._scim_token()
        return {"headers": {"Authorization": f"Bearer {tok}"}} if tok else {}

    def _validate_credentials(self) -> bool:
        auth = self._get_auth()
        return bool((auth[0] and auth[1]) or self._scim_token())

    def test_connection(self) -> bool:
        """Verify Gong API credentials via `/v2/users`."""
        if not self._validate_credentials():
            return False
        try:
            resp = safe_http_request("GET", f"{self.base_url}/v2/users", timeout=30, **self._rest_kwargs())
            return resp.status_code == 200
        except Exception as exc:
            logger.error("Gong connection test failed for %s: %s", self.system.name, exc)
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """Sync Gong users (cursor-paginated) and optional Workspaces & Permission Profiles."""
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        req_kw = self._rest_kwargs()

        try:
            cursor: Optional[str] = None
            while True:
                params = {"cursor": cursor} if cursor else None
                call_kw = {**req_kw, **({"params": params} if params else {})}
                resp = safe_http_request("GET", f"{self.base_url}/v2/users", timeout=30, **call_kw)
                resp.raise_for_status()
                data = resp.json() or {}
                for user in data.get("users") or []:
                    uid = str(user.get("id") or "")
                    if not uid:
                        continue
                    full_name = f"{user.get('firstName', '')} {user.get('lastName', '')}".strip()
                    email = user.get("emailAddress") or ""
                    su = self.registry.register_user(
                        system=self.system,
                        account=None,
                        user_id=uid,
                        name=full_name or email or uid,
                        email=email,
                        status="active" if user.get("active", True) else "inactive",
                        raw_data={
                            "title": user.get("title"),
                            "phoneNumber": user.get("phoneNumber"),
                            "extension": user.get("extension"),
                            "managerId": user.get("managerId"),
                        },
                    )
                    if user.get("title") and su.title != user.get("title"):
                        su.title = user.get("title")
                        su.save(update_fields=["title"])
                    stats["users_synced"] += 1

                cursor = (data.get("records") or {}).get("cursor")
                if not cursor:
                    break

            if (self.system.config or {}).get("sync_workspaces"):
                self._sync_workspaces_and_profiles(stats, req_kw)

            self.system.last_sync = timezone.now()
            self.system.status = System.SystemStatus.ACTIVE
            self.system.save()
            return stats
        except Exception as exc:
            logger.error("Sync failed for Gong system %s: %s", self.system.name, exc)
            self.system.status = System.SystemStatus.INACTIVE
            self.system.save()
            raise exc

    def _sync_workspaces_and_profiles(self, stats: Dict[str, Any], req_kw: Dict[str, Any]) -> None:
        """Sync Gong Workspaces (`SystemAccount`) and Permission Profiles (`SystemGroup`)."""
        ws_resp = safe_http_request("GET", f"{self.base_url}/v2/workspaces", timeout=20, **req_kw)
        if ws_resp.status_code != 200:
            return
        for ws in (ws_resp.json() or {}).get("workspaces") or []:
            ws_id = str(ws.get("id") or "")
            if not ws_id:
                continue
            acc = self.registry.register_account(
                system=self.system, account_id=ws_id, name=ws.get("name") or ws_id
            )
            p_resp = safe_http_request(
                "GET",
                f"{self.base_url}/v2/permission-profile",
                params={"workspaceId": ws_id},
                timeout=20,
                **req_kw,
            )
            if p_resp.status_code != 200:
                continue
            for prof in (p_resp.json() or {}).get("profiles") or []:
                pid = str(prof.get("id") or "")
                pname = prof.get("name") or pid
                if not pid:
                    continue
                grp = self.registry.register_group(system=self.system, group_id=pid, name=pname)
                stats["groups_synced"] += 1
                u_resp = safe_http_request(
                    "GET",
                    f"{self.base_url}/v2/permission-profile/users",
                    params={"profileId": pid},
                    timeout=20,
                    **req_kw,
                )
                if u_resp.status_code == 200:
                    for pu in (u_resp.json() or {}).get("users") or []:
                        su = SystemUser.all_objects.filter(
                            system=self.system, user_id=str(pu.get("id") or "")
                        ).first()
                        if su:
                            grp.members.add(su)
                            self.registry.register_access(
                                user=su,
                                account=acc,
                                resource_type="permission_profile",
                                resource_id=pid,
                                access_level=pname,
                            )
                            stats["access_records_synced"] += 1

    def _lookup_scim_user_id(self, email_or_id: str, headers: Dict[str, str]) -> Optional[str]:
        su = SystemUser.all_objects.filter(system=self.system, user_id=email_or_id).first()
        email = su.email if su and su.email else email_or_id
        escaped_email = str(email).replace("\\", "\\\\").replace('"', '\\"')
        resp = safe_http_request(
            "GET",
            f"{self.scim_base_url}/Users",
            headers=headers,
            params={"filter": f'userName eq "{escaped_email}"'},
            timeout=20,
        )
        if resp.status_code == 200:
            resources = (resp.json() or {}).get("Resources") or []
            if resources:
                return str(resources[0].get("id"))
        return None

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Create or reactivate a Gong seat via SCIM v2 (`scim_bearer_token`)."""
        tok = self._scim_token()
        if not tok:
            return {
                "status": "manual_required",
                "reason": "Configure 'scim_bearer_token' in Gong credentials for direct SCIM provisioning, or fulfill via Jira ITSM.",
            }
        headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/scim+json"}
        scim_id = self._lookup_scim_user_id(external_id, headers)
        if scim_id:
            resp = safe_http_request(
                "PATCH",
                f"{self.scim_base_url}/Users/{quote(scim_id, safe='')}",
                headers=headers,
                json={"schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"], "Operations": [{"op": "replace", "path": "active", "value": True}]},
                timeout=20,
            )
        else:
            local = external_id.split("@")[0]
            body: Dict[str, Any] = {
                "schemas": ["urn:ietf:params:scim:schemas:core:2.0:User"],
                "userName": external_id,
                "name": {"givenName": local, "familyName": "User"},
                "emails": [{"value": external_id, "primary": True}],
                "active": True,
            }
            if role_or_group and role_or_group != "__ACCOUNT__":
                body["roles"] = [{"value": role_or_group, "primary": True}]
            resp = safe_http_request("POST", f"{self.scim_base_url}/Users", headers=headers, json=body, timeout=20)
        return {"status": "success", "external_id": external_id} if resp.status_code < 300 else {"status": "failed", "error": resp.text}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Deactivate a Gong seat via SCIM v2 (`active=false`), or escalate if read-only keys."""
        tok = self._scim_token()
        if not tok:
            return {
                "status": "manual_required",
                "reason": "Gong REST API keys are read-only; configure 'scim_bearer_token' for direct SCIM offboarding or fulfill via Jira ITSM.",
            }
        headers = {"Authorization": f"Bearer {tok}", "Content-Type": "application/scim+json"}
        scim_id = self._lookup_scim_user_id(external_id, headers) or external_id
        resp = safe_http_request(
            "PATCH",
            f"{self.scim_base_url}/Users/{quote(str(scim_id), safe='')}",
            headers=headers,
            json={
                "schemas": ["urn:ietf:params:scim:api:messages:2.0:PatchOp"],
                "Operations": [{"op": "replace", "path": "active", "value": False}],
            },
            timeout=20,
        )
        return {"status": "success", "scim_id": scim_id} if resp.status_code < 300 else {"status": "failed", "error": resp.text}

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError("Gong connector does not support ingestion.")
