"""Cloudflare Account Members & Zero Trust Access Connector (Sync, Role UUID Resolution & Write Ops)."""

import logging
from typing import Any, Dict, List
from urllib.parse import quote

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from .base import BaseConnector

logger = logging.getLogger(__name__)


class CloudflareConnector(BaseConnector):
    """Synchronizes Cloudflare Account members + Zero Trust seats and executes direct JML writes."""

    API_URL = "https://api.cloudflare.com/client/v4"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        config = self.system.config or {}
        self.account_id = str(
            config.get("account_id") or self.credentials.get("account_id") or ""
        ).strip()
        self.token = str(
            self.credentials.get("api_token")
            or self.credentials.get("token")
            or self.credentials.get("access_token")
            or ""
        ).strip()
        self.sync_zero_trust = bool(config.get("sync_zero_trust", True))
        self.session = SafeHTTPSession()
        if self.token:
            self.session.headers.update(
                {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
            )

    def _validate_credentials(self) -> bool:
        return bool(self.token and self.account_id)

    def _encoded_account(self) -> str:
        return quote(self.account_id, safe="")

    def _paginate_cf(self, path: str, allow_optional_fail: bool = False) -> List[Dict[str, Any]]:
        items: List[Dict[str, Any]] = []
        page = 1
        while page <= 50:
            resp = self.session.request(
                "GET",
                f"{self.API_URL}{path}",
                params={"page": page, "per_page": 50},
                timeout=25,
            )
            if allow_optional_fail and resp.status_code in (401, 403, 404):
                return items
            resp.raise_for_status()
            payload = resp.json() or {}
            batch = payload.get("result") or []
            if not isinstance(batch, list) or not batch:
                break
            items.extend(batch)
            info = payload.get("result_info") or {}
            total_pages = int(info.get("total_pages") or 1)
            if page >= total_pages or len(batch) < 50:
                break
            page += 1
        return items

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            resp = self.session.request(
                "GET", f"{self.API_URL}/accounts/{self._encoded_account()}", timeout=20
            )
            return resp.status_code == 200 and bool((resp.json() or {}).get("success", False))
        except Exception as exc:
            logger.error("Cloudflare connection test failed for %s: %s", self.system.name, exc)
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        enc_acc = self._encoded_account()
        users_by_email: Dict[str, SystemUser] = {}

        for m in self._paginate_cf(f"/accounts/{enc_acc}/members"):
            member_id = str(m.get("id"))
            u_obj = m.get("user") or {}
            email = str(u_obj.get("email") or "").strip().lower()
            if not member_id or not email:
                continue
            full_name = " ".join(
                p for p in [u_obj.get("first_name"), u_obj.get("last_name")] if p
            ).strip() or email
            raw_status = str(m.get("status") or "accepted").lower()
            norm_status = "active" if raw_status in ("accepted", "pending", "active") else "inactive"
            roles = [r for r in (m.get("roles") or []) if isinstance(r, dict)]
            primary_role = (roles[0].get("name") if roles else None) or "Member"

            sys_user = self.registry.register_user(
                system=self.system,
                account=None,
                user_id=member_id,
                name=full_name,
                email=email,
                status=norm_status,
                raw_data={
                    "member_id": member_id,
                    "mfa_enabled": bool(u_obj.get("two_factor_authentication_enabled")),
                    "roles": roles,
                },
            )
            sys_user.role = str(primary_role)
            sys_user.save(update_fields=["role"])
            users_by_email[email] = sys_user
            stats["users_synced"] += 1

            for r in roles or [{"id": "member", "name": "Member"}]:
                r_id = str(r.get("id") or r.get("name"))
                r_name = str(r.get("name") or r_id)
                grp = self.registry.register_group(system=self.system, group_id=r_id, name=r_name)
                grp.members.add(sys_user)
                self.registry.register_access(
                    user=sys_user,
                    account=None,
                    resource_type="cloudflare_role",
                    resource_id=r_id,
                    access_level=r_name,
                )
                stats["access_records_synced"] += 1

        if self.sync_zero_trust:
            for zt in self._paginate_cf(f"/accounts/{enc_acc}/access/users", allow_optional_fail=True):
                email = str(zt.get("email") or "").strip().lower()
                if not email or not (zt.get("access_seat") or zt.get("gateway_seat")):
                    continue
                seat_uid = zt.get("seat_uid")
                su = users_by_email.get(email)
                if su is None:
                    su = self.registry.register_user(
                        system=self.system,
                        account=None,
                        user_id=str(zt.get("id") or email),
                        name=zt.get("name") or email,
                        email=email,
                        status="active",
                        raw_data={"seat_uid": seat_uid, "zero_trust_only": True},
                    )
                    users_by_email[email] = su
                    stats["users_synced"] += 1
                elif seat_uid:
                    raw = dict(su.raw_data or {})
                    raw["seat_uid"] = seat_uid
                    su.raw_data = raw
                    su.save(update_fields=["raw_data"])

                self.registry.register_access(
                    user=su,
                    account=None,
                    resource_type="zero_trust_seat",
                    resource_id=str(seat_uid or zt.get("id") or email),
                    access_level="ZeroTrustSeat",
                )
                stats["access_records_synced"] += 1

        return stats

    def _resolve_role_uuid(self, role_or_group: str) -> str:
        target = (role_or_group or "").strip()
        roles = self._paginate_cf(f"/accounts/{self._encoded_account()}/roles")
        for r in roles:
            if str(r.get("id")) == target or str(r.get("name", "")).lower() == target.lower():
                return str(r["id"])
        for r in roles:
            if target.lower() in str(r.get("name", "")).lower():
                return str(r["id"])
        raise ValueError(f"Could not resolve Cloudflare role '{role_or_group}'")

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Cloudflare token or account_id"}
        try:
            role_uuid = self._resolve_role_uuid(role_or_group)
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}

        resp = self.session.request(
            "POST",
            f"{self.API_URL}/accounts/{self._encoded_account()}/members",
            json={"email": external_id, "roles": [role_uuid], "status": "pending"},
            timeout=25,
        )
        if 200 <= resp.status_code < 300:
            return {"status": "success", "email": external_id, "role_id": role_uuid}
        return {"status": "failed", "error": f"Cloudflare invite HTTP {resp.status_code}"}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing Cloudflare token or account_id"}
        enc_acc = self._encoded_account()
        existing = SystemUser.all_objects.filter(
            system=self.system, email__iexact=external_id
        ).first() or SystemUser.all_objects.filter(
            system=self.system, user_id=external_id
        ).first()

        seat_uid = (existing.raw_data or {}).get("seat_uid") if existing else None
        member_id = existing.user_id if existing and not (existing.raw_data or {}).get("zero_trust_only") else None

        revoked_any = False
        if member_id:
            resp = self.session.request(
                "DELETE",
                f"{self.API_URL}/accounts/{enc_acc}/members/{quote(str(member_id), safe='')}",
                timeout=25,
            )
            if 200 <= resp.status_code < 300:
                revoked_any = True
            else:
                return {"status": "failed", "error": f"Cloudflare revoke HTTP {resp.status_code}"}

        if seat_uid:
            zt_resp = self.session.request(
                "PATCH",
                f"{self.API_URL}/accounts/{enc_acc}/access/seats",
                json=[{"seat_uid": seat_uid, "access_seat": False, "gateway_seat": False}],
                timeout=25,
            )
            if 200 <= zt_resp.status_code < 300:
                revoked_any = True

        if revoked_any:
            return {"status": "success", "member_id": member_id, "seat_uid": seat_uid}
        return {"status": "manual_required", "error": f"Cloudflare member '{external_id}' not found"}
