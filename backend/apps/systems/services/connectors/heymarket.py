"""Heymarket Shared Inbox & Team Creator Governance Connector (API Secret JWT + Bearer)."""

import logging
import time
from typing import Any, Dict, List, Optional
from urllib.parse import quote

import jwt

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from .base import BaseConnector
from .manifest import ConnectorManifest

logger = logging.getLogger(__name__)


class HeymarketConnector(BaseConnector):
    """Synchronizes Heymarket shared inboxes and team members/creators with direct JML writes."""

    DEFAULT_API_URL = "https://api.heymarket.com/v1"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        config = self.system.config or {}
        raw_url = (config.get("api_url") or self.DEFAULT_API_URL).rstrip("/")
        self.api_url = ConnectorManifest.validate_safe_url(raw_url)
        self.secret_id = str(self.credentials.get("secret_id") or "").strip()
        self.secret_key = str(self.credentials.get("secret_key") or "").strip()
        self.static_token = str(
            self.credentials.get("access_token")
            or self.credentials.get("api_token")
            or self.credentials.get("jwt")
            or ""
        ).strip()
        self.default_inbox_ids = list(config.get("default_inbox_ids") or [])
        self.session = SafeHTTPSession()
        token = self._mint_or_get_token()
        if token:
            self.session.headers.update(
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            )

    def _validate_credentials(self) -> bool:
        return bool((self.secret_id and self.secret_key) or self.static_token)

    def _mint_or_get_token(self) -> Optional[str]:
        """Mint a short-lived HS256 JWT from Heymarket API Secret ID/Key, or return static token."""
        if self.secret_id and self.secret_key:
            now = int(time.time())
            payload = {"iss": self.secret_id, "iat": now, "exp": now + 300}
            return jwt.encode(payload, self.secret_key, algorithm="HS256", headers={"kid": self.secret_id})
        return self.static_token or None

    def _refresh_auth_header(self) -> None:
        token = self._mint_or_get_token()
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    @staticmethod
    def _unwrap_list(payload: Any, *keys: str) -> List[Dict[str, Any]]:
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
            self._refresh_auth_header()
            resp = self.session.request("GET", f"{self.api_url}/inboxes", timeout=20)
            return resp.status_code == 200
        except Exception as exc:
            logger.error("Heymarket connection test failed for %s: %s", self.system.name, exc)
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        self._refresh_auth_header()
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        users_by_id: Dict[str, SystemUser] = {}

        inboxes_resp = self.session.request("GET", f"{self.api_url}/inboxes", timeout=25)
        inboxes_resp.raise_for_status()
        inboxes = self._unwrap_list(inboxes_resp.json(), "inboxes", "data")

        users_resp = self.session.request("GET", f"{self.api_url}/users", timeout=25)
        users: List[Dict[str, Any]] = []
        if users_resp.status_code == 200:
            users = self._unwrap_list(users_resp.json(), "users", "creators", "members", "data")

        for u in users:
            uid = str(u.get("id") or u.get("creator_id") or u.get("email") or "").strip()
            email = str(u.get("email") or "").strip().lower()
            if not uid or not email:
                continue
            active = u.get("active", True) and str(u.get("status", "active")).lower() != "inactive"
            role = str(u.get("role") or "creator")
            sys_user = self.registry.register_user(
                system=self.system,
                account=None,
                user_id=uid,
                name=u.get("name") or email,
                email=email,
                status="active" if active else "inactive",
                raw_data=u,
            )
            sys_user.role = role
            sys_user.save(update_fields=["role"])
            self.registry.register_access(
                user=sys_user,
                account=None,
                resource_type="heymarket_org",
                resource_id="team",
                access_level=role,
            )
            users_by_id[uid] = sys_user
            stats["users_synced"] += 1
            stats["access_records_synced"] += 1

        for inbox in inboxes:
            inbox_id = str(inbox.get("id") or inbox.get("inbox_id") or "").strip()
            if not inbox_id:
                continue
            inbox_name = inbox.get("name") or inbox.get("phone_number") or f"Inbox {inbox_id}"
            sys_group = self.registry.register_group(
                system=self.system,
                group_id=f"inbox:{inbox_id}",
                name=f"Inbox: {inbox_name}",
            )
            stats["groups_synced"] += 1

            for member in self._unwrap_list(inbox, "users", "creators", "members"):
                mid = str(member.get("id") or member.get("creator_id") or "").strip()
                memail = str(member.get("email") or "").strip().lower()
                su = users_by_id.get(mid)
                if not su and mid and memail:
                    su = self.registry.register_user(
                        system=self.system,
                        account=None,
                        user_id=mid,
                        name=member.get("name") or memail,
                        email=memail,
                        status="active",
                        raw_data=member,
                    )
                    users_by_id[mid] = su
                    stats["users_synced"] += 1
                if su:
                    sys_group.members.add(su)
                    self.registry.register_access(
                        user=su,
                        account=None,
                        resource_type="heymarket_inbox",
                        resource_id=inbox_id,
                        access_level=str(member.get("role") or "creator"),
                        metadata={"phone_number": inbox.get("phone_number")},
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
            return {"status": "failed", "error": "Missing Heymarket credentials."}
        self._refresh_auth_header()
        target = (role_or_group or "creator").strip()
        inbox_ids: List[str] = []
        role = target
        if target.lower().startswith("inbox:"):
            parts = target.split(":")
            inbox_ids = [parts[1]] if len(parts) > 1 and parts[1] else []
            role = parts[2] if len(parts) > 2 else "creator"
        elif self.default_inbox_ids:
            inbox_ids = [str(i) for i in self.default_inbox_ids]

        existing = self._resolve_user(external_id)
        uid = existing.user_id if existing else None
        if not uid:
            resp = self.session.request(
                "POST",
                f"{self.api_url}/users",
                json={"email": external_id, "role": role},
                timeout=25,
            )
            if resp.status_code in (403, 404, 405, 501):
                return {"status": "manual_required", "error": f"Heymarket user write HTTP {resp.status_code}"}
            if not (200 <= resp.status_code < 300):
                return {"status": "failed", "error": f"Heymarket provision HTTP {resp.status_code}"}
            uid = str((resp.json() or {}).get("id") or external_id)

        for iid in inbox_ids:
            enc_iid = quote(str(iid), safe="")
            iresp = self.session.request(
                "POST",
                f"{self.api_url}/inboxes/{enc_iid}/users",
                json={"user_id": uid, "email": external_id, "role": role},
                timeout=25,
            )
            if iresp.status_code in (403, 404, 405, 501):
                return {"status": "manual_required", "error": f"Heymarket inbox write HTTP {iresp.status_code}"}
            if not (200 <= iresp.status_code < 300):
                return {"status": "failed", "error": f"Heymarket inbox assign HTTP {iresp.status_code}"}

        return {"status": "success", "user_id": uid, "inboxes_assigned": inbox_ids}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Heymarket credentials."}
        self._refresh_auth_header()
        existing = self._resolve_user(external_id)
        uid = existing.user_id if existing else external_id
        if not uid or "@" in str(uid):
            return {"status": "manual_required", "error": f"Cannot resolve Heymarket user_id for {external_id}"}

        enc_uid = quote(str(uid), safe="")
        target = (role_or_group or "__ACCOUNT__").strip()
        if target.lower().startswith("inbox:"):
            inbox_id = quote(target.split(":", 1)[1], safe="")
            resp = self.session.request(
                "DELETE", f"{self.api_url}/inboxes/{inbox_id}/users/{enc_uid}", timeout=25
            )
        else:
            resp = self.session.request("DELETE", f"{self.api_url}/users/{enc_uid}", timeout=25)

        if resp.status_code in (200, 202, 204):
            return {"status": "success", "user_id": uid}
        if resp.status_code in (403, 404, 405, 501):
            return {"status": "manual_required", "error": f"Heymarket revoke HTTP {resp.status_code}"}
        return {"status": "failed", "error": f"Heymarket revoke HTTP {resp.status_code}"}
