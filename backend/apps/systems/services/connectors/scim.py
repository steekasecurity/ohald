"""RFC 7644 SCIM 2.0 Connector supporting identity/group sync, provisioning, and revocation."""

import logging
from typing import Any, Dict

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemGroup, SystemUser
from .base import BaseConnector
from .manifest import ConnectorManifest

logger = logging.getLogger(__name__)


class SCIMConnector(BaseConnector):
    """Standard SCIM 2.0 connector (`/Users` & `/Groups`)."""

    SCIM_PATCH_SCHEMA = "urn:ietf:params:scim:api:messages:2.0:PatchOp"
    SCIM_USER_SCHEMA = "urn:ietf:params:scim:schemas:core:2.0:User"

    def __init__(self, system: System) -> None:
        super().__init__(system)
        self.base_url = ((self.system.config or {}).get("base_url") or "").rstrip("/")
        self.token = self.credentials.get("bearer_token") or self.credentials.get("api_token")
        self.session = SafeHTTPSession()
        if self.token:
            self.session.headers.update(
                {
                    "Authorization": f"Bearer {self.token}",
                    "Accept": "application/scim+json, application/json",
                }
            )

    def _validate_credentials(self) -> bool:
        return bool(self.base_url and self.token)

    def _url(self, path: str) -> str:
        rel = path if path.startswith("/") else f"/{path}"
        return ConnectorManifest.validate_safe_url(f"{self.base_url}{rel}")

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        try:
            resp = self.session.safe_request(
                "GET", self._url("/Users"), params={"count": 1}, timeout=20
            )
            return resp.status_code == 200
        except Exception as exc:
            logger.error(f"SCIM connection test failed for {self.system.name}: {exc}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        start_index = 1
        page_size = 100

        while True:
            resp = self.session.safe_request(
                "GET",
                self._url("/Users"),
                params={"startIndex": start_index, "count": page_size},
                timeout=30,
            )
            resp.raise_for_status()
            payload = resp.json()
            resources = payload.get("Resources", [])
            if not resources:
                break

            for res in resources:
                emails = res.get("emails") or []
                primary_email = next(
                    (e.get("value") for e in emails if e.get("primary")),
                    emails[0].get("value") if emails else res.get("userName"),
                )
                if not primary_email:
                    continue
                name_obj = res.get("name") or {}
                full_name = (
                    name_obj.get("formatted")
                    or f"{name_obj.get('givenName', '')} {name_obj.get('familyName', '')}".strip()
                    or res.get("displayName")
                    or primary_email
                )
                self.registry.register_user(
                    system=self.system,
                    account=None,
                    user_id=str(res["id"]),
                    name=full_name,
                    email=primary_email,
                    status="active" if res.get("active", True) else "inactive",
                    raw_data=res,
                )
                stats["users_synced"] += 1

            total = payload.get("totalResults", len(resources))
            start_index += len(resources)
            if start_index > total:
                break

        grp_resp = self.session.safe_request("GET", self._url("/Groups"), timeout=30)
        if grp_resp.status_code == 200:
            for grp in grp_resp.json().get("Resources", []):
                sys_group = self.registry.register_group(
                    system=self.system,
                    group_id=str(grp["id"]),
                    name=grp.get("displayName") or str(grp["id"]),
                )
                stats["groups_synced"] += 1
                for member in grp.get("members") or []:
                    member_id = str(member.get("value", ""))
                    sys_user = SystemUser.all_objects.filter(
                        system=self.system, user_id=member_id
                    ).first()
                    if sys_user:
                        sys_group.members.add(sys_user)
                        self.registry.register_access(
                            user=sys_user,
                            account=None,
                            resource_type="group",
                            resource_id=str(grp["id"]),
                            access_level=grp.get("displayName", "member"),
                        )
                        stats["access_records_synced"] += 1

        return stats

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing SCIM base_url or bearer_token"}

        group = SystemGroup.all_objects.filter(
            system=self.system, name__iexact=role_or_group
        ).first()
        sys_user = SystemUser.all_objects.filter(
            system=self.system, email__iexact=external_id
        ).first()

        if not sys_user:
            create_resp = self.session.safe_request(
                "POST",
                self._url("/Users"),
                json={
                    "schemas": [self.SCIM_USER_SCHEMA],
                    "userName": external_id,
                    "emails": [{"value": external_id, "primary": True}],
                    "active": True,
                },
                timeout=25,
            )
            if create_resp.status_code not in (200, 201):
                return {"status": "failed", "error": f"SCIM user create HTTP {create_resp.status_code}"}
            user_scim_id = str(create_resp.json().get("id", external_id))
        else:
            user_scim_id = sys_user.user_id

        if group:
            patch_resp = self.session.safe_request(
                "PATCH",
                self._url(f"/Groups/{group.group_id}"),
                json={
                    "schemas": [self.SCIM_PATCH_SCHEMA],
                    "Operations": [{"op": "add", "path": "members", "value": [{"value": user_scim_id}]}],
                },
                timeout=25,
            )
            if patch_resp.status_code not in (200, 204):
                return {"status": "failed", "error": f"SCIM group add HTTP {patch_resp.status_code}"}

        return {"status": "success", "external_id": user_scim_id, "role": role_or_group}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self._validate_credentials():
            return {"status": "failed", "error": "Missing SCIM base_url or bearer_token"}

        sys_user = (
            SystemUser.all_objects.filter(system=self.system, user_id=external_id).first()
            or SystemUser.all_objects.filter(system=self.system, email__iexact=external_id).first()
        )
        target_id = sys_user.user_id if sys_user else external_id

        if role_or_group and role_or_group not in ("__ACCOUNT__", "member"):
            group = SystemGroup.all_objects.filter(
                system=self.system, name__iexact=role_or_group
            ).first()
            if group:
                resp = self.session.safe_request(
                    "PATCH",
                    self._url(f"/Groups/{group.group_id}"),
                    json={
                        "schemas": [self.SCIM_PATCH_SCHEMA],
                        "Operations": [{"op": "remove", "path": f'members[value eq "{target_id}"]'}],
                    },
                    timeout=25,
                )
                if resp.status_code in (200, 204):
                    return {"status": "success", "action": "removed_from_group"}

        resp = self.session.safe_request(
            "PATCH",
            self._url(f"/Users/{target_id}"),
            json={
                "schemas": [self.SCIM_PATCH_SCHEMA],
                "Operations": [{"op": "replace", "path": "active", "value": False}],
            },
            timeout=25,
        )
        if resp.status_code in (200, 204):
            return {"status": "success", "action": "deactivated"}
        return {"status": "failed", "error": f"SCIM deactivate HTTP {resp.status_code}"}
