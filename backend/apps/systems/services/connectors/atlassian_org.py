"""Atlassian Admin Organization (`org_id`) Sync & Lifecycle Helper."""

from typing import Any, Callable, Dict, Optional
from urllib.parse import quote

from django.utils import timezone

from apps.systems.models import System, SystemUser


class AtlassianAdminOrgHelper:
    """Handles Atlassian Admin `/admin/v1/orgs/{org_id}` & `/admin/v2/orgs/{org_id}` operations."""

    def __init__(self, connector: Any, http_fn: Callable[..., Any]) -> None:
        self.connector = connector
        self.system: System = connector.system
        self.registry = connector.registry
        self.org_id = quote(str(connector.org_id), safe="")
        self.directory_id: Optional[str] = connector.directory_id
        self.headers = connector._headers()
        self.http = http_fn

    def sync_org(self) -> Dict[str, Any]:
        """Synchronize Atlassian Admin Organization users, product seats, and directory groups."""
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        next_url: Optional[str] = f"https://api.atlassian.com/admin/v1/orgs/{self.org_id}/users"

        while next_url:
            resp = self.http("GET", next_url, headers=self.headers, timeout=30)
            resp.raise_for_status()
            payload = resp.json() or {}
            for u in payload.get("data") or []:
                if u.get("account_type") and u.get("account_type") not in {"atlassian", "customer"}:
                    continue
                acc_id = str(u.get("account_id") or "")
                if not acc_id:
                    continue
                acct_status = str(u.get("account_status") or "active").lower()
                sys_user = self.registry.register_user(
                    system=self.system,
                    account=None,
                    user_id=acc_id,
                    name=u.get("name") or u.get("email") or acc_id,
                    email=u.get("email") or "",
                    status="active" if acct_status == "active" else "inactive",
                    last_login=u.get("last_active"),
                    raw_data={"account_status": acct_status, "billable": u.get("access_billable")},
                )
                stats["users_synced"] += 1
                for prod in u.get("product_access") or []:
                    pkey = str(prod.get("key") or prod.get("id") or "atlassian-product")
                    self.registry.register_access(
                        user=sys_user,
                        account=None,
                        resource_type="product",
                        resource_id=pkey,
                        access_level=str(prod.get("name") or pkey),
                    )
                    stats["access_records_synced"] += 1
            next_url = (payload.get("links") or {}).get("next")

        dir_id = self.directory_id
        if not dir_id:
            d_resp = self.http(
                "GET",
                f"https://api.atlassian.com/admin/v2/orgs/{self.org_id}/directories",
                headers=self.headers,
                timeout=20,
            )
            if d_resp.status_code == 200:
                dirs = (d_resp.json() or {}).get("data") or []
                if dirs:
                    dir_id = str(dirs[0].get("directoryId") or dirs[0].get("id") or "")

        if dir_id:
            self._sync_directory_groups(dir_id, stats)

        self.system.last_sync = timezone.now()
        self.system.status = System.SystemStatus.ACTIVE
        self.system.save()
        return stats

    def _sync_directory_groups(self, dir_id: str, stats: Dict[str, Any]) -> None:
        g_url: Optional[str] = (
            f"https://api.atlassian.com/admin/v2/orgs/{self.org_id}/directories/{quote(dir_id, safe='')}/groups"
        )
        while g_url:
            g_resp = self.http("GET", g_url, headers=self.headers, timeout=30)
            if g_resp.status_code >= 400:
                break
            g_data = g_resp.json() or {}
            for grp in g_data.get("data") or []:
                gid = str(grp.get("id") or grp.get("name") or "")
                if not gid:
                    continue
                sys_group = self.registry.register_group(
                    system=self.system, group_id=gid, name=grp.get("name") or gid
                )
                stats["groups_synced"] += 1
                m_url = (
                    f"https://api.atlassian.com/admin/v1/orgs/{self.org_id}"
                    f"/directory/groups/{quote(gid, safe='')}/memberships"
                )
                m_resp = self.http("GET", m_url, headers=self.headers, timeout=20)
                if m_resp.status_code == 200:
                    for mem in (m_resp.json() or {}).get("data") or []:
                        mid = str(mem.get("account_id") or "")
                        su = SystemUser.all_objects.filter(system=self.system, user_id=mid).first()
                        if su:
                            sys_group.members.add(su)
                            self.registry.register_access(
                                user=su,
                                account=None,
                                resource_type="group",
                                resource_id=gid,
                                access_level=grp.get("name") or "member",
                            )
                            stats["access_records_synced"] += 1
            g_url = (g_data.get("links") or {}).get("next")

    def provision(self, account_id: str, entitlement: str) -> Dict[str, Any]:
        """Restore suspended org account or add user to Atlassian Admin directory group."""
        acc_id = quote(account_id, safe="")
        if entitlement in ("__ACCOUNT__", ""):
            url = f"https://api.atlassian.com/admin/v1/orgs/{self.org_id}/directory/users/{acc_id}/restore-access"
            resp = self.http("POST", url, headers=self.headers, json={}, timeout=20)
        else:
            url = (
                f"https://api.atlassian.com/admin/v1/orgs/{self.org_id}"
                f"/directory/groups/{quote(entitlement, safe='')}/memberships"
            )
            resp = self.http("POST", url, headers=self.headers, json={"account_id": acc_id}, timeout=20)
        return (
            {"status": "success", "account_id": acc_id}
            if resp.status_code < 300
            else {"status": "failed", "error": resp.text}
        )

    def revoke(self, account_id: str, entitlement: str) -> Dict[str, Any]:
        """Suspend user across the Atlassian Admin Organization or remove directory group membership."""
        acc_id = quote(account_id, safe="")
        if entitlement in ("__ACCOUNT__", ""):
            url = f"https://api.atlassian.com/admin/v1/orgs/{self.org_id}/directory/users/{acc_id}/suspend-access"
            resp = self.http("POST", url, headers=self.headers, json={}, timeout=20)
        else:
            url = (
                f"https://api.atlassian.com/admin/v1/orgs/{self.org_id}"
                f"/directory/groups/{quote(entitlement, safe='')}/memberships/{acc_id}"
            )
            resp = self.http("DELETE", url, headers=self.headers, timeout=20)
        return (
            {"status": "success", "account_id": acc_id}
            if resp.status_code < 300
            else {"status": "failed", "error": resp.text}
        )
