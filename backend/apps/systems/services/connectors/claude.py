"""Claude.ai / Anthropic Admin API Connector (Organization Users, Invites & Workspaces)."""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from .base import BaseConnector
from .manifest import ConnectorManifest

logger = logging.getLogger(__name__)

_ORG_ROLE_ALIASES = {
    "member": "user",
    "user": "user",
    "developer": "developer",
    "billing": "billing",
    "admin": "admin",
    "claude_code": "claude_code_user",
    "claude_code_user": "claude_code_user",
}


class ClaudeConnector(BaseConnector):
    """Synchronizes Anthropic Organization Users, Pending Invites, and Workspaces."""

    DEFAULT_API_URL = "https://api.anthropic.com/v1/organizations"
    DEFAULT_VERSION = "2023-06-01"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        config = self.system.config or {}
        raw_url = (config.get("api_url") or self.DEFAULT_API_URL).rstrip("/")
        self.api_url = ConnectorManifest.validate_safe_url(raw_url)
        self.admin_api_key = str(
            self.credentials.get("admin_api_key")
            or self.credentials.get("api_key")
            or self.credentials.get("x_api_key")
            or ""
        ).strip()
        self.api_version = str(config.get("anthropic_version") or self.DEFAULT_VERSION).strip()
        self.session = SafeHTTPSession()
        if self.admin_api_key:
            self.session.headers.update(
                {
                    "x-api-key": self.admin_api_key,
                    "anthropic-version": self.api_version,
                    "content-type": "application/json",
                }
            )

    def _validate_credentials(self) -> bool:
        return bool(self.admin_api_key)

    def _paginate(self, path: str) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        after_id: Optional[str] = None
        for _ in range(50):
            params: Dict[str, Any] = {"limit": 100}
            if after_id:
                params["after_id"] = after_id
            resp = self.session.request("GET", f"{self.api_url}{path}", params=params, timeout=25)
            resp.raise_for_status()
            payload = resp.json() or {}
            batch = payload.get("data") or []
            if not isinstance(batch, list) or not batch:
                break
            items.extend(batch)
            if not payload.get("has_more"):
                break
            after_id = payload.get("last_id") or batch[-1].get("id")
            if not after_id:
                break
        return items

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            resp = self.session.request("GET", f"{self.api_url}/users", params={"limit": 1}, timeout=20)
            return resp.status_code == 200
        except Exception as exc:
            logger.error("Claude Admin API connection test failed for %s: %s", self.system.name, exc)
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        users_by_id: Dict[str, SystemUser] = {}
        active_emails = set()

        for u in self._paginate("/users"):
            uid = str(u.get("id") or "").strip()
            email = str(u.get("email") or "").strip().lower()
            if not uid or not email:
                continue
            role = str(u.get("role") or "user")
            sys_user = self.registry.register_user(
                system=self.system,
                account=None,
                user_id=uid,
                name=u.get("name") or email,
                email=email,
                status="active",
                raw_data=u,
            )
            sys_user.role = role
            sys_user.save(update_fields=["role"])
            self.registry.register_access(
                user=sys_user,
                account=None,
                resource_type="claude_org",
                resource_id="organization",
                access_level=role,
            )
            users_by_id[uid] = sys_user
            active_emails.add(email)
            stats["users_synced"] += 1
            stats["access_records_synced"] += 1

        for inv in self._paginate("/invites"):
            if str(inv.get("status") or "").lower() != "pending":
                continue
            inv_id = str(inv.get("id") or "").strip()
            email = str(inv.get("email") or "").strip().lower()
            if not inv_id or not email or email in active_emails:
                continue
            role = str(inv.get("role") or "user")
            inv_user = self.registry.register_user(
                system=self.system,
                account=None,
                user_id=f"invite:{inv_id}",
                name=email,
                email=email,
                status="invited",
                raw_data=inv,
            )
            inv_user.role = role
            inv_user.save(update_fields=["role"])
            self.registry.register_access(
                user=inv_user,
                account=None,
                resource_type="claude_invite",
                resource_id=inv_id,
                access_level=role,
            )
            stats["users_synced"] += 1
            stats["access_records_synced"] += 1

        for ws in self._paginate("/workspaces"):
            if ws.get("archived_at"):
                continue
            ws_id = str(ws.get("id") or "").strip()
            if not ws_id:
                continue
            sys_group = self.registry.register_group(
                system=self.system,
                group_id=ws_id,
                name=ws.get("name") or ws_id,
            )
            stats["groups_synced"] += 1
            enc_ws = quote(ws_id, safe="")
            for wm in self._paginate(f"/workspaces/{enc_ws}/members"):
                su = users_by_id.get(str(wm.get("user_id") or ""))
                if su:
                    sys_group.members.add(su)
                    ws_role = str(wm.get("workspace_role") or "workspace_user")
                    self.registry.register_access(
                        user=su,
                        account=None,
                        resource_type="claude_workspace",
                        resource_id=ws_id,
                        access_level=ws_role,
                    )
                    stats["access_records_synced"] += 1

        return stats

    def _resolve_user(self, external_id: str) -> Optional[SystemUser]:
        return (
            SystemUser.all_objects.filter(system=self.system, email__iexact=external_id).first()
            or SystemUser.all_objects.filter(system=self.system, user_id=external_id).first()
        )

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Anthropic admin_api_key."}
        target = (role_or_group or "user").strip()

        if target.lower().startswith("workspace:"):
            parts = target.split(":")
            ws_id = quote(parts[1], safe="")
            ws_role = parts[2] if len(parts) > 2 else "workspace_user"
            existing = self._resolve_user(external_id)
            if existing and not existing.user_id.startswith("invite:"):
                resp = self.session.request(
                    "POST",
                    f"{self.api_url}/workspaces/{ws_id}/members",
                    json={"user_id": existing.user_id, "workspace_role": ws_role},
                    timeout=25,
                )
                if 200 <= resp.status_code < 300:
                    return {"status": "success", "workspace_id": parts[1], "workspace_role": ws_role}
                return {"status": "failed", "error": f"Claude workspace member HTTP {resp.status_code}"}
            target = "user"

        mapped_role = _ORG_ROLE_ALIASES.get(target.lower(), target)
        resp = self.session.request(
            "POST",
            f"{self.api_url}/invites",
            json={"email": external_id, "role": mapped_role},
            timeout=25,
        )
        if 200 <= resp.status_code < 300:
            return {"status": "success", "action": "invited", "role": mapped_role}
        return {"status": "failed", "error": f"Claude invite HTTP {resp.status_code}"}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Anthropic admin_api_key."}
        existing = self._resolve_user(external_id)
        uid = existing.user_id if existing else external_id
        target = (role_or_group or "__ACCOUNT__").strip()

        if target.lower().startswith("workspace:"):
            ws_id = quote(target.split(":")[1], safe="")
            resp = self.session.request(
                "DELETE",
                f"{self.api_url}/workspaces/{ws_id}/members/{quote(str(uid), safe='')}",
                timeout=25,
            )
            if resp.status_code in (200, 202, 204):
                return {"status": "success", "removed_from_workspace": ws_id}
            return {"status": "failed", "error": f"Claude workspace revoke HTTP {resp.status_code}"}

        if str(uid).startswith("invite:"):
            inv_id = quote(str(uid).split(":", 1)[1], safe="")
            resp = self.session.request("DELETE", f"{self.api_url}/invites/{inv_id}", timeout=25)
        elif not str(uid).startswith("usr_"):
            return {"status": "manual_required", "error": f"Cannot resolve Claude user/invite id for {external_id}"}
        else:
            resp = self.session.request(
                "DELETE", f"{self.api_url}/users/{quote(str(uid), safe='')}", timeout=25
            )

        if resp.status_code in (200, 202, 204):
            return {"status": "success", "user_id": uid}
        return {"status": "failed", "error": f"Claude revoke HTTP {resp.status_code}"}
