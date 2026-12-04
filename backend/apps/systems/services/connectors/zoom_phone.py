"""Zoom Phone Unassigned DID Discovery, Assignment, Reclamation & User Lifecycle Helper."""

import logging
from typing import Any, Dict, List, Optional
from urllib.parse import quote

from apps.core.utils.http_safety import safe_http_request
from apps.users.models import User

logger = logging.getLogger(__name__)


class ZoomPhoneHelper:
    """Manages Zoom user creation/activation, Zoom Phone DID pool assignment, and DID reclamation."""

    API_BASE = "https://api.zoom.us/v2"

    def __init__(
        self, access_token: str, config: Optional[Dict[str, Any]] = None, org_id: Any = None
    ) -> None:
        self.access_token = access_token
        self.config = config or {}
        self.org_id = org_id

    def _headers(self) -> Dict[str, str]:
        return {"Authorization": f"Bearer {self.access_token}", "Content-Type": "application/json"}

    def ensure_zoom_user(self, external_id: str, license_type: int = 2) -> Optional[str]:
        """Lookup or create/activate a Zoom user for `external_id` and return their Zoom user_id."""
        enc = quote(external_id.strip(), safe="@._-")
        lookup = safe_http_request("GET", f"{self.API_BASE}/users/{enc}", headers=self._headers(), timeout=25)
        if lookup.status_code == 200:
            u = lookup.json() or {}
            uid = str(u.get("id") or external_id)
            if str(u.get("status") or "").lower() == "inactive":
                safe_http_request(
                    "PUT",
                    f"{self.API_BASE}/users/{quote(uid, safe='')}/status",
                    headers=self._headers(),
                    json={"action": "activate"},
                    timeout=25,
                )
            return uid

        org_user = User.objects.filter(organization_id=self.org_id, email__iexact=external_id).first()
        parts = org_user.name.split(" ", 1) if org_user and org_user.name else ["Zoom", "User"]
        first_name, last_name = parts[0], (parts[1] if len(parts) > 1 else "User")
        action = str(self.config.get("create_action") or "create")
        cresp = safe_http_request(
            "POST",
            f"{self.API_BASE}/users",
            headers=self._headers(),
            json={
                "action": action,
                "user_info": {
                    "email": external_id.strip(),
                    "type": license_type,
                    "first_name": first_name,
                    "last_name": last_name,
                },
            },
            timeout=25,
        )
        if 200 <= cresp.status_code < 300:
            return str((cresp.json() or {}).get("id") or external_id)
        return None

    def get_user_phone_numbers(self, zoom_user_id: str) -> List[Dict[str, Any]]:
        """Return currently assigned Zoom Phone DIDs (`[{'id': ..., 'number': ...}]`) for a user."""
        enc_uid = quote(str(zoom_user_id), safe="@._-")
        resp = safe_http_request(
            "GET", f"{self.API_BASE}/phone/users/{enc_uid}", headers=self._headers(), timeout=25
        )
        if resp.status_code != 200:
            return []
        nums = (resp.json() or {}).get("phone_numbers") or []
        return [n for n in nums if isinstance(n, dict) and n.get("id")]

    def pick_unassigned_number(
        self,
        preferred_area_code: Optional[str] = None,
        site_id: Optional[str] = None,
        exact_number: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """Query `GET /v2/phone/numbers?type=unassigned` and pick the best matching DID."""
        params: Dict[str, Any] = {"type": "unassigned", "page_size": 100}
        eff_site = site_id or self.config.get("site_id")
        if eff_site:
            params["site_id"] = eff_site

        resp = safe_http_request(
            "GET", f"{self.API_BASE}/phone/numbers", headers=self._headers(), params=params, timeout=25
        )
        if resp.status_code != 200:
            return None
        pool = [
            n
            for n in (resp.json() or {}).get("phone_numbers", [])
            if isinstance(n, dict) and n.get("id") and n.get("number")
        ]
        if not pool:
            return None

        if exact_number:
            norm = exact_number.strip()
            return next((item for item in pool if item["number"] == norm or item["id"] == norm), None)

        pref = (preferred_area_code or self.config.get("preferred_area_code") or "").strip()
        if pref:
            clean_pref = pref if pref.startswith("+") else (f"+1{pref}" if len(pref) == 3 and pref.isdigit() else pref)
            for item in pool:
                num_str = str(item.get("number") or "")
                if num_str.startswith(clean_pref) or pref in num_str:
                    return item
            if self.config.get("strict_area_code"):
                return None

        return pool[0]

    def assign_phone_number(
        self,
        zoom_user_id: str,
        preferred_area_code: Optional[str] = None,
        site_id: Optional[str] = None,
        exact_number: Optional[str] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Enable Zoom Phone on `zoom_user_id` and assign an unassigned E.164 DID."""
        existing_nums = self.get_user_phone_numbers(zoom_user_id)
        if existing_nums and not exact_number:
            return {
                "status": "already_assigned",
                "dry_run": dry_run,
                "assigned_phone_number": existing_nums[0].get("number"),
                "phone_number_id": existing_nums[0].get("id"),
            }

        chosen = self.pick_unassigned_number(
            preferred_area_code=preferred_area_code, site_id=site_id, exact_number=exact_number
        )
        if not chosen:
            return {
                "status": "no_unassigned_numbers",
                "dry_run": dry_run,
                "error": "No matching unassigned Zoom Phone numbers available in pool.",
            }

        if dry_run:
            return {
                "status": "dry_run",
                "dry_run": True,
                "user_id": zoom_user_id,
                "candidate_phone_number": chosen["number"],
                "candidate_phone_number_id": chosen["id"],
            }

        enc_uid = quote(str(zoom_user_id), safe="@._-")
        safe_http_request(
            "PATCH",
            f"{self.API_BASE}/users/{enc_uid}/settings",
            headers=self._headers(),
            json={"feature": {"zoom_phone": True}},
            timeout=25,
        )
        calling_plan_type = self.config.get("calling_plan_type")
        if calling_plan_type:
            safe_http_request(
                "POST",
                f"{self.API_BASE}/phone/users/{enc_uid}/calling_plans",
                headers=self._headers(),
                json=[{"type": int(calling_plan_type)}],
                timeout=25,
            )

        assign_resp = safe_http_request(
            "POST",
            f"{self.API_BASE}/phone/users/{enc_uid}/phone_numbers",
            headers=self._headers(),
            json={"phone_numbers": [{"id": chosen["id"], "number": chosen["number"]}]},
            timeout=25,
        )
        if 200 <= assign_resp.status_code < 300:
            return {
                "status": "success",
                "dry_run": False,
                "assigned_phone_number": chosen["number"],
                "phone_number_id": chosen["id"],
            }
        return {"status": "failed", "error": f"Zoom Phone assign HTTP {assign_resp.status_code}"}

    def reclaim_all_phone_numbers(self, zoom_user_id: str) -> List[str]:
        """Unassign all Zoom Phone DIDs from `zoom_user_id` so they return to the unassigned pool."""
        reclaimed: List[str] = []
        enc_uid = quote(str(zoom_user_id), safe="@._-")
        for item in self.get_user_phone_numbers(zoom_user_id):
            pid = quote(str(item["id"]), safe="")
            dresp = safe_http_request(
                "DELETE",
                f"{self.API_BASE}/phone/users/{enc_uid}/phone_numbers/{pid}",
                headers=self._headers(),
                timeout=25,
            )
            if dresp.status_code in (200, 202, 204):
                reclaimed.append(str(item.get("number") or item["id"]))
        return reclaimed
