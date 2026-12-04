"""Zoom Workplace & Zoom Phone Connector (Sync, Provision, Auto DID Assignment & Reclamation)."""

import json
import logging
from typing import Any, Dict, Optional
from urllib.parse import quote

from apps.core.utils.http_safety import safe_http_request
from apps.systems.models import System, SystemAccess, SystemGroup, SystemUser
from .base import BaseConnector
from .oauth_token_exchange import resolve_zoom_access_token
from .zoom_phone import ZoomPhoneHelper

logger = logging.getLogger(__name__)


class ZoomConnector(BaseConnector):
    """Synchronizes Zoom users, groups, and Zoom Phone DIDs with direct JML + DID pool automation."""

    API_BASE = "https://api.zoom.us/v2"

    def _get_access_token(self) -> Optional[str]:
        return resolve_zoom_access_token(self.credentials)

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self._get_access_token()}", "Content-Type": "application/json"}

    def _validate_credentials(self) -> bool:
        return bool(self._get_access_token())

    def test_connection(self) -> bool:
        if not self._get_access_token():
            return False
        try:
            resp = safe_http_request("GET", f"{self.API_BASE}/users?page_size=1", headers=self._headers(), timeout=30)
            return resp.status_code == 200
        except Exception as exc:
            logger.error(f"Zoom connection test failed for {self.system.name}: {exc}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        headers = {"Authorization": f"Bearer {self._get_access_token()}"}
        org_id = self.system.organization_id

        next_page_token = ""
        while True:
            params: Dict[str, Any] = {"page_size": 30}
            if next_page_token:
                params["next_page_token"] = next_page_token
            response = safe_http_request("GET", f"{self.API_BASE}/users", headers=headers, params=params, timeout=30)
            response.raise_for_status()
            data = response.json()
            for user in data.get("users", []):
                SystemUser.objects.update_or_create(
                    system=self.system,
                    user_id=user["id"],
                    defaults={
                        "organization_id": org_id,
                        "name": f"{user.get('first_name', '')} {user.get('last_name', '')}".strip() or user.get("email"),
                        "email": user.get("email"),
                        "status": "active" if user.get("status") == "active" else "inactive",
                        "raw_data": {"type": user.get("type"), "pmi": user.get("pmi"), "verified": user.get("verified")},
                    },
                )
                stats["users_synced"] += 1
            next_page_token = data.get("next_page_token")
            if not next_page_token:
                break

        grp_resp = safe_http_request("GET", f"{self.API_BASE}/groups", headers=headers, timeout=30)
        grp_resp.raise_for_status()
        for group in grp_resp.json().get("groups", []):
            sys_group, _ = SystemGroup.objects.update_or_create(
                system=self.system, group_id=group["id"], defaults={"name": group.get("name"), "organization_id": org_id}
            )
            stats["groups_synced"] += 1
            m_next = ""
            while True:
                m_params: Dict[str, Any] = {"page_size": 30}
                if m_next:
                    m_params["next_page_token"] = m_next
                m_resp = safe_http_request(
                    "GET", f"{self.API_BASE}/groups/{group['id']}/members", headers=headers, params=m_params, timeout=30
                )
                m_resp.raise_for_status()
                m_data = m_resp.json()
                for member in m_data.get("members", []):
                    sys_user = SystemUser.objects.filter(system=self.system, user_id=member["id"]).first()
                    if sys_user:
                        sys_group.members.add(sys_user)
                        SystemAccess.objects.update_or_create(
                            user=sys_user,
                            resource_type="group",
                            resource_id=group["id"],
                            defaults={"access_level": "member", "organization_id": org_id},
                        )
                        stats["access_records_synced"] += 1
                m_next = m_data.get("next_page_token")
                if not m_next:
                    break

        if (self.system.config or {}).get("sync_zoom_phone"):
            resp = safe_http_request("GET", f"{self.API_BASE}/phone/users", headers=headers, timeout=25)
            if resp.status_code == 200:
                for pu in (resp.json() or {}).get("users", []):
                    su = SystemUser.objects.filter(system=self.system, email__iexact=str(pu.get("email") or "")).first()
                    for num in (pu.get("phone_numbers") or []) if su else []:
                        if num.get("number"):
                            SystemAccess.objects.update_or_create(
                                user=su,
                                resource_type="zoom_phone",
                                resource_id=num["number"],
                                defaults={"access_level": "assigned", "metadata": {"phone_number_id": num.get("id")}, "organization_id": org_id},
                            )
                            stats["access_records_synced"] += 1
        return stats

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        token = self._get_access_token()
        if not token:
            return {"status": "failed", "error": "Missing Zoom access_token."}
        cfg = self.system.config or {}
        helper = ZoomPhoneHelper(token, cfg, org_id=self.system.organization_id)
        target = (role_or_group or "Licensed").strip()
        license_type = 1 if target.lower() in {"basic", "1"} else int(cfg.get("default_license_type", 2))

        uid = helper.ensure_zoom_user(external_id, license_type=license_type)
        if not uid:
            return {"status": "failed", "error": f"Failed creating or resolving Zoom user {external_id}"}

        result: Dict[str, Any] = {"status": "success", "user_id": uid}
        if target.lower().startswith("group:"):
            gid = quote(target.split(":", 1)[1].strip(), safe="")
            safe_http_request(
                "POST", f"{self.API_BASE}/groups/{gid}/members", headers=self._headers(), json={"members": [{"email": external_id}]}, timeout=25
            )

        if bool(cfg.get("auto_assign_zoom_phone")) or target.lower().startswith(("zoom_phone", "phone:")):
            hint = target.split(":", 1)[1].strip() if target.lower().startswith("phone:") else ""
            exact_num = hint if hint and hint != "auto" and len(hint) >= 10 else None
            pref_area = hint if hint and hint != "auto" and not exact_num else None
            phone_res = helper.assign_phone_number(
                zoom_user_id=uid, preferred_area_code=pref_area, exact_number=exact_num, dry_run=False
            )
            result["zoom_phone"] = phone_res
            if phone_res.get("assigned_phone_number"):
                result["assigned_phone_number"] = phone_res["assigned_phone_number"]
            elif phone_res.get("status") == "failed":
                return {"status": "failed", "error": phone_res.get("error", "Zoom Phone assignment failed")}
        return result

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        token = self._get_access_token()
        if not token:
            return {"status": "failed", "error": "Missing Zoom access_token."}
        cfg = self.system.config or {}
        existing = (
            SystemUser.all_objects.filter(system=self.system, email__iexact=external_id).first()
            or SystemUser.all_objects.filter(system=self.system, user_id=external_id).first()
        )
        uid = existing.user_id if existing else external_id
        helper = ZoomPhoneHelper(token, cfg, org_id=self.system.organization_id)
        target = (role_or_group or "__ACCOUNT__").strip()

        reclaimed_dids = helper.reclaim_all_phone_numbers(uid)
        if target.lower().startswith(("zoom_phone", "phone:")):
            return {"status": "success", "user_id": uid, "reclaimed_phone_numbers": reclaimed_dids}

        enc_uid = quote(str(uid), safe="@._-")
        if cfg.get("delete_on_revoke"):
            resp = safe_http_request("DELETE", f"{self.API_BASE}/users/{enc_uid}", headers=self._headers(), params={"action": "disassociate"}, timeout=25)
        else:
            resp = safe_http_request("PUT", f"{self.API_BASE}/users/{enc_uid}/status", headers=self._headers(), json={"action": "deactivate"}, timeout=25)

        if resp.status_code in (200, 202, 204):
            return {"status": "success", "user_id": uid, "reclaimed_phone_numbers": reclaimed_dids}
        return {"status": "failed", "error": f"Zoom revoke HTTP {resp.status_code}"}
