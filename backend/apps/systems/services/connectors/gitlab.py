"""GitLab SaaS Group & Self-Managed Connector (Sync, SAML Email Enrichment, Provision & Revoke)."""

import logging
from typing import Any, Dict, List
from urllib.parse import quote

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from .base import BaseConnector
from .manifest import ConnectorManifest

logger = logging.getLogger(__name__)

_LEVEL_TO_ROLE = {
    10: "Guest",
    20: "Reporter",
    30: "Developer",
    40: "Maintainer",
    50: "Owner",
}
_ROLE_TO_LEVEL = {name.lower(): lvl for lvl, name in _LEVEL_TO_ROLE.items()}
_ROLE_TO_LEVEL.update({"member": 30, "admin": 50, "readonly": 20})


class GitLabConnector(BaseConnector):
    """Synchronizes GitLab group/instance members and subgroups with direct JML writes."""

    DEFAULT_API_URL = "https://gitlab.com/api/v4"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        config = self.system.config or {}
        raw_url = (config.get("api_url") or self.DEFAULT_API_URL).rstrip("/")
        self.api_url = ConnectorManifest.validate_safe_url(raw_url)
        self.group_id = str(config.get("group_id") or self.credentials.get("group_id") or "").strip()
        self.private_token = str(self.credentials.get("private_token") or "").strip()
        self.bearer_token = str(
            self.credentials.get("access_token") or self.credentials.get("token") or ""
        ).strip()
        self.block_on_revoke = bool(config.get("block_on_revoke", False))
        self.session = SafeHTTPSession()
        if self.private_token:
            self.session.headers.update({"PRIVATE-TOKEN": self.private_token})
        elif self.bearer_token:
            self.session.headers.update({"Authorization": f"Bearer {self.bearer_token}"})

    def _validate_credentials(self) -> bool:
        return bool(self.private_token or self.bearer_token)

    def _encoded_group(self, gid: str) -> str:
        return quote(str(gid), safe="")

    def _paginate_get(self, path: str) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        page = 1
        while page <= 50:
            resp = self.session.request(
                "GET",
                f"{self.api_url}{path}",
                params={"per_page": 100, "page": page},
                timeout=25,
            )
            resp.raise_for_status()
            batch = resp.json()
            if not isinstance(batch, list) or not batch:
                break
            items.extend(batch)
            next_page = (resp.headers or {}).get("X-Next-Page") or (resp.headers or {}).get("x-next-page")
            if next_page:
                page = int(next_page)
            elif len(batch) < 100:
                break
            else:
                page += 1
        return items

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            probe = (
                f"/groups/{self._encoded_group(self.group_id)}"
                if self.group_id
                else "/user"
            )
            resp = self.session.request("GET", f"{self.api_url}{probe}", timeout=20)
            return resp.status_code == 200
        except Exception as exc:
            logger.error("GitLab connection test failed for %s: %s", self.system.name, exc)
            return False

    @staticmethod
    def _extract_email(member: Dict[str, Any]) -> str:
        saml_ident = member.get("group_saml_identity") or {}
        extern_uid = str(saml_ident.get("extern_uid") or "").strip()
        for candidate in (
            member.get("email"),
            member.get("public_email"),
            extern_uid if "@" in extern_uid else "",
        ):
            if candidate and "@" in str(candidate):
                return str(candidate).strip().lower()
        username = str(member.get("username") or member.get("id") or "unknown")
        return f"{username}@users.noreply.gitlab.com"

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        list_path = (
            f"/groups/{self._encoded_group(self.group_id)}/members/all"
            if self.group_id
            else "/users"
        )
        users_by_id: Dict[str, SystemUser] = {}

        for m in self._paginate_get(list_path):
            uid = str(m.get("id"))
            state = str(m.get("state") or "active").lower()
            status_val = "active" if state == "active" else "inactive"
            level_int = int(m.get("access_level") or (50 if m.get("is_admin") else 30))
            role_label = _LEVEL_TO_ROLE.get(level_int, f"Level-{level_int}")
            email = self._extract_email(m)

            sys_user = self.registry.register_user(
                system=self.system,
                account=None,
                user_id=uid,
                name=m.get("name") or m.get("username") or email,
                email=email,
                status=status_val,
                raw_data=m,
            )
            sys_user.role = role_label
            sys_user.save(update_fields=["role"])
            self.registry.register_access(
                user=sys_user,
                account=None,
                resource_type="gitlab_group" if self.group_id else "gitlab_instance",
                resource_id=self.group_id or "instance",
                access_level=role_label,
            )
            users_by_id[uid] = sys_user
            stats["users_synced"] += 1
            stats["access_records_synced"] += 1

        if self.group_id:
            enc_gid = self._encoded_group(self.group_id)
            for sub in self._paginate_get(f"/groups/{enc_gid}/subgroups"):
                sub_id = str(sub.get("id"))
                sys_group = self.registry.register_group(
                    system=self.system,
                    group_id=sub_id,
                    name=sub.get("full_path") or sub.get("name") or sub_id,
                )
                stats["groups_synced"] += 1
                for sm in self._paginate_get(f"/groups/{self._encoded_group(sub_id)}/members"):
                    su = users_by_id.get(str(sm.get("id")))
                    if su:
                        sys_group.members.add(su)
                        sub_role = _LEVEL_TO_ROLE.get(int(sm.get("access_level") or 30), "Developer")
                        self.registry.register_access(
                            user=su,
                            account=None,
                            resource_type="gitlab_subgroup",
                            resource_id=sub_id,
                            access_level=f"subgroup:{sub_id}:{sub_role}",
                        )
                        stats["access_records_synced"] += 1
        return stats

    def _resolve_level(self, role_or_group: str) -> int:
        if role_or_group.isdigit():
            return int(role_or_group)
        return _ROLE_TO_LEVEL.get((role_or_group or "developer").strip().lower(), 30)

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials() or not self.group_id:
            return {"status": "manual_required", "error": "GitLab group_id and token required"}
        enc_gid = self._encoded_group(self.group_id)
        access_level = self._resolve_level(role_or_group)
        existing = SystemUser.all_objects.filter(
            system=self.system, email__iexact=external_id
        ).first() or SystemUser.all_objects.filter(
            system=self.system, user_id=external_id
        ).first()

        if existing and existing.user_id.isdigit():
            resp = self.session.request(
                "POST",
                f"{self.api_url}/groups/{enc_gid}/members",
                json={"user_id": int(existing.user_id), "access_level": access_level},
                timeout=25,
            )
        else:
            resp = self.session.request(
                "POST",
                f"{self.api_url}/groups/{enc_gid}/invitations",
                json={"email": external_id, "access_level": access_level},
                timeout=25,
            )
        if 200 <= resp.status_code < 300:
            return {"status": "success", "access_level": access_level}
        return {"status": "failed", "error": f"GitLab provision HTTP {resp.status_code}"}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing GitLab token"}
        existing = SystemUser.all_objects.filter(
            system=self.system, email__iexact=external_id
        ).first() or SystemUser.all_objects.filter(
            system=self.system, user_id=external_id
        ).first()
        uid = existing.user_id if existing else external_id
        if not str(uid).isdigit():
            return {"status": "manual_required", "error": f"Cannot resolve numeric GitLab user_id for {external_id}"}

        if self.group_id:
            enc_gid = self._encoded_group(self.group_id)
            resp = self.session.request(
                "DELETE", f"{self.api_url}/groups/{enc_gid}/members/{quote(str(uid), safe='')}", timeout=25
            )
        elif self.block_on_revoke:
            resp = self.session.request(
                "POST", f"{self.api_url}/users/{quote(str(uid), safe='')}/block", timeout=25
            )
        else:
            return {"status": "manual_required", "error": "Configure group_id or block_on_revoke=true"}

        if resp.status_code in (200, 201, 204):
            return {"status": "success", "user_id": uid}
        return {"status": "failed", "error": f"GitLab revoke HTTP {resp.status_code}"}
