"""Chili Piper Edge API Connector (Workspaces, Teams, Round-Robin Routing & User Copy/JML)."""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemAccount, SystemUser
from .base import BaseConnector
from .manifest import ConnectorManifest

logger = logging.getLogger(__name__)


class ChiliPiperConnector(BaseConnector):
    """Synchronizes Chili Piper Fire Edge Workspaces, Teams, and Users with direct JML writes."""

    DEFAULT_API_URL = "https://fire.chilipiper.com/api/fire-edge/v1/org"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        config = self.system.config or {}
        raw_url = (config.get("api_url") or self.DEFAULT_API_URL).rstrip("/")
        self.api_url = ConnectorManifest.validate_safe_url(raw_url)
        self.api_token = str(
            self.credentials.get("api_token") or self.credentials.get("access_token") or ""
        ).strip()
        self.default_workspace_id = str(config.get("default_workspace_id") or "").strip()
        self.default_team_id = str(config.get("default_team_id") or "").strip()
        self.session = SafeHTTPSession()
        if self.api_token:
            self.session.headers.update(
                {"Authorization": f"Bearer {self.api_token}", "Content-Type": "application/json"}
            )

    def _validate_credentials(self) -> bool:
        return bool(self.api_token)

    @staticmethod
    def _unwrap_items(payload: Any, *keys: str) -> List[Dict[str, Any]]:
        if isinstance(payload, list):
            return [x for x in payload if isinstance(x, dict)]
        if isinstance(payload, dict):
            for key in keys:
                val = payload.get(key)
                if isinstance(val, list):
                    return [x for x in val if isinstance(x, dict)]
        return []

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            resp = self.session.request("GET", f"{self.api_url}/workspaces", timeout=20)
            return resp.status_code == 200
        except Exception as exc:
            logger.error("Chili Piper connection test failed for %s: %s", self.system.name, exc)
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        ws_map: Dict[str, SystemAccount] = {}
        users_by_id: Dict[str, SystemUser] = {}

        ws_resp = self.session.request("GET", f"{self.api_url}/workspaces", timeout=25)
        ws_resp.raise_for_status()
        for ws in self._unwrap_items(ws_resp.json(), "workspaces", "results", "data"):
            ws_id = str(ws.get("id") or ws.get("workspaceId") or "").strip()
            if not ws_id:
                continue
            ws_map[ws_id] = self.registry.register_account(
                system=self.system,
                account_id=ws_id,
                name=ws.get("name") or f"Workspace {ws_id}",
            )

        usr_resp = self.session.request("GET", f"{self.api_url}/users", timeout=25)
        usr_resp.raise_for_status()
        for u in self._unwrap_items(usr_resp.json(), "users", "results", "data"):
            uid = str(u.get("id") or u.get("userId") or "").strip()
            email = str(u.get("email") or "").strip().lower()
            if not uid or not email:
                continue
            status_raw = str(u.get("status") or ("active" if u.get("active", True) else "inactive")).lower()
            is_active = status_raw in {"active", "enabled", "licensed"}
            role = str(u.get("role") or "BOOKER")
            ws_ids = u.get("workspaceIds") or ([] if not u.get("workspaceId") else [u.get("workspaceId")])
            primary_ws = ws_map.get(str(ws_ids[0])) if ws_ids else None

            sys_user = self.registry.register_user(
                system=self.system,
                account=primary_ws,
                user_id=uid,
                name=u.get("name") or f"{u.get('firstName', '')} {u.get('lastName', '')}".strip() or email,
                email=email,
                status="active" if is_active else "inactive",
                raw_data=u,
            )
            sys_user.role = role
            sys_user.save(update_fields=["role"])
            self.registry.register_access(
                user=sys_user,
                account=primary_ws,
                resource_type="chilipiper_org",
                resource_id="organization",
                access_level=role,
            )
            stats["users_synced"] += 1
            stats["access_records_synced"] += 1
            for wid in ws_ids:
                self.registry.register_access(
                    user=sys_user,
                    account=ws_map.get(str(wid)),
                    resource_type="chilipiper_workspace",
                    resource_id=str(wid),
                    access_level=role,
                )
                stats["access_records_synced"] += 1
            users_by_id[uid] = sys_user

        teams_resp = self.session.request("GET", f"{self.api_url}/teams", timeout=25)
        teams = (
            self._unwrap_items(teams_resp.json(), "teams", "results", "data")
            if teams_resp.status_code == 200
            else []
        )
        for team in teams:
            tid = str(team.get("id") or team.get("teamId") or "").strip()
            if not tid:
                continue
            ws_acct = ws_map.get(str(team.get("workspaceId") or ""))
            sys_group = self.registry.register_group(
                system=self.system,
                group_id=f"team:{tid}",
                name=team.get("name") or f"Team {tid}",
                account=ws_acct,
            )
            stats["groups_synced"] += 1
            for member in self._unwrap_items(team, "members", "users"):
                mid = str(member.get("userId") or member.get("id") or "").strip()
                su = users_by_id.get(mid)
                if su:
                    sys_group.members.add(su)
                    weight = member.get("weight")
                    self.registry.register_access(
                        user=su,
                        account=ws_acct,
                        resource_type="chilipiper_team",
                        resource_id=tid,
                        access_level="member",
                        metadata={"weight": weight} if weight is not None else {},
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
            return {"status": "failed", "error": "Missing Chili Piper api_token."}
        target = (role_or_group or "BOOKER").strip()

        if target.lower().startswith("clone:"):
            src_ident = target.split(":", 1)[1].strip()
            src_user = self._resolve_user(src_ident)
            src_id = src_user.user_id if src_user else src_ident
            resp = self.session.request(
                "POST",
                f"{self.api_url}/users/copy",
                json={"sourceUserId": src_id, "email": external_id},
                timeout=25,
            )
        elif target.lower().startswith("team:"):
            tid = quote(target.split(":", 1)[1].strip(), safe="")
            resp = self.session.request(
                "POST",
                f"{self.api_url}/teams/{tid}/users",
                json={"email": external_id},
                timeout=25,
            )
        elif target.lower().startswith("workspace:"):
            wid = quote(target.split(":", 1)[1].strip(), safe="")
            resp = self.session.request(
                "POST",
                f"{self.api_url}/workspaces/{wid}/users",
                json={"email": external_id},
                timeout=25,
            )
        else:
            payload: Dict[str, Any] = {"email": external_id, "role": target}
            if self.default_workspace_id:
                payload["workspaceId"] = self.default_workspace_id
            if self.default_team_id:
                payload["teamId"] = self.default_team_id
            resp = self.session.request("POST", f"{self.api_url}/users", json=payload, timeout=25)

        if 200 <= resp.status_code < 300:
            return {"status": "success", "role_or_group": target}
        if resp.status_code in (403, 404, 405, 501):
            return {"status": "manual_required", "error": f"Chili Piper write HTTP {resp.status_code}"}
        return {"status": "failed", "error": f"Chili Piper provision HTTP {resp.status_code}"}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Chili Piper api_token."}
        existing = self._resolve_user(external_id)
        uid = existing.user_id if existing else external_id
        if not uid or "@" in str(uid):
            return {"status": "manual_required", "error": f"Cannot resolve Chili Piper userId for {external_id}"}

        enc_uid = quote(str(uid), safe="")
        target = (role_or_group or "__ACCOUNT__").strip()
        if target.lower().startswith("team:"):
            tid = quote(target.split(":", 1)[1].strip(), safe="")
            resp = self.session.request("DELETE", f"{self.api_url}/teams/{tid}/users/{enc_uid}", timeout=25)
        elif target.lower().startswith("workspace:"):
            wid = quote(target.split(":", 1)[1].strip(), safe="")
            resp = self.session.request(
                "DELETE", f"{self.api_url}/workspaces/{wid}/users/{enc_uid}", timeout=25
            )
        else:
            resp = self.session.request("DELETE", f"{self.api_url}/users/{enc_uid}", timeout=25)

        if resp.status_code in (200, 202, 204):
            return {"status": "success", "user_id": uid}
        if resp.status_code in (403, 404, 405, 501):
            return {"status": "manual_required", "error": f"Chili Piper revoke HTTP {resp.status_code}"}
        return {"status": "failed", "error": f"Chili Piper revoke HTTP {resp.status_code}"}
