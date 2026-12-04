"""GitHub Organization & Enterprise Cloud Connector (Sync + Team/Org Grant & Revoke)."""

import logging
from typing import Any, Dict, List

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from .base import BaseConnector
from .manifest import ConnectorManifest

logger = logging.getLogger(__name__)


class GitHubConnector(BaseConnector):
    """Synchronizes GitHub Org members, outside collaborators, and teams, with direct JML writes."""

    DEFAULT_API_URL = "https://api.github.com"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        config = self.system.config or {}
        raw_url = (config.get("api_url") or self.DEFAULT_API_URL).rstrip("/")
        self.api_url = ConnectorManifest.validate_safe_url(raw_url, resolve_dns=False)
        self.org = config.get("org") or self.credentials.get("org") or ""
        self.token = self.credentials.get("token") or self.credentials.get("access_token") or ""
        self.session = SafeHTTPSession()
        if self.token:
            self.session.headers.update(
                {
                    "Authorization": f"Bearer {self.token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                }
            )

    def _validate_credentials(self) -> bool:
        return bool(self.token and self.org)

    def _paginate_get(self, path: str) -> List[Dict[str, Any]]:
        url = f"{self.api_url}{path}"
        items: List[Dict[str, Any]] = []
        while url:
            resp = self.session.request("GET", url, params={"per_page": 100}, timeout=25)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                items.extend(data)
            next_link = (resp.links or {}).get("next", {}).get("url")
            url = next_link
        return items

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            resp = self.session.request("GET", f"{self.api_url}/orgs/{self.org}", timeout=20)
            return resp.status_code == 200
        except Exception as exc:
            logger.error(f"GitHub connection test failed for {self.system.name}: {exc}")
            return False

    def _register_github_login(
        self, login: str, role_label: str, is_outside: bool = False
    ) -> SystemUser:
        detail_resp = self.session.request("GET", f"{self.api_url}/users/{login}", timeout=20)
        profile = detail_resp.json() if detail_resp.status_code == 200 else {}
        email = profile.get("email") or f"{login}@users.noreply.github.com"
        full_name = profile.get("name") or login
        sys_user = self.registry.register_user(
            system=self.system,
            account=None,
            user_id=login,
            name=full_name,
            email=email,
            status="active",
            raw_data={"login": login, "outside_collaborator": is_outside, **profile},
        )
        self.registry.register_access(
            user=sys_user,
            account=None,
            resource_type="org_role",
            resource_id=self.org,
            access_level=role_label,
        )
        return sys_user

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        seen_logins: Dict[str, SystemUser] = {}

        for member in self._paginate_get(f"/orgs/{self.org}/members"):
            login = member["login"]
            role_label = "owner" if member.get("site_admin") else "member"
            seen_logins[login] = self._register_github_login(login, role_label, is_outside=False)
            stats["users_synced"] += 1
            stats["access_records_synced"] += 1

        for collab in self._paginate_get(f"/orgs/{self.org}/outside_collaborators"):
            login = collab["login"]
            if login not in seen_logins:
                seen_logins[login] = self._register_github_login(
                    login, "outside_collaborator", is_outside=True
                )
                stats["users_synced"] += 1
                stats["access_records_synced"] += 1

        for team in self._paginate_get(f"/orgs/{self.org}/teams"):
            slug = team["slug"]
            sys_group = self.registry.register_group(
                system=self.system,
                group_id=slug,
                name=team.get("name") or slug,
            )
            stats["groups_synced"] += 1
            for tm in self._paginate_get(f"/orgs/{self.org}/teams/{slug}/members"):
                sys_user = seen_logins.get(tm["login"])
                if sys_user:
                    sys_group.members.add(sys_user)
                    self.registry.register_access(
                        user=sys_user,
                        account=None,
                        resource_type="team",
                        resource_id=slug,
                        access_level=f"team:{slug}",
                    )
                    stats["access_records_synced"] += 1

        return stats

    def _resolve_username(self, external_id: str) -> str:
        if "@" in external_id:
            found = SystemUser.all_objects.filter(
                system=self.system, email__iexact=external_id
            ).first()
            if found:
                return found.user_id
        return external_id

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing GitHub token or org"}
        username = self._resolve_username(external_id)
        if role_or_group and role_or_group not in ("member", "admin", "__ACCOUNT__"):
            slug = role_or_group.removeprefix("team:")
            url = f"{self.api_url}/orgs/{self.org}/teams/{slug}/memberships/{username}"
            resp = self.session.request("PUT", url, json={"role": "member"}, timeout=25)
        else:
            gh_role = "admin" if role_or_group == "admin" else "member"
            url = f"{self.api_url}/orgs/{self.org}/memberships/{username}"
            resp = self.session.request("PUT", url, json={"role": gh_role}, timeout=25)
        if 200 <= resp.status_code < 300:
            return {"status": "success", "username": username, "role": role_or_group}
        return {"status": "failed", "error": f"GitHub provision HTTP {resp.status_code}"}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing GitHub token or org"}
        username = self._resolve_username(external_id)
        if role_or_group and role_or_group not in ("__ACCOUNT__", "member", "admin", "Maintainer"):
            slug = role_or_group.removeprefix("team:")
            url = f"{self.api_url}/orgs/{self.org}/teams/{slug}/memberships/{username}"
            resp = self.session.request("DELETE", url, timeout=25)
        else:
            url = f"{self.api_url}/orgs/{self.org}/memberships/{username}"
            resp = self.session.request("DELETE", url, timeout=25)
            if resp.status_code == 404:
                collab_url = f"{self.api_url}/orgs/{self.org}/outside_collaborators/{username}"
                resp = self.session.request("DELETE", collab_url, timeout=25)
        if resp.status_code in (200, 204):
            return {"status": "success", "username": username}
        return {"status": "failed", "error": f"GitHub revoke HTTP {resp.status_code}"}
