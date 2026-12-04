"""Dependency-Ordered Salesforce User Profile & Entitlement Cloning Service."""

import logging
import re
from typing import Any, Dict, List, Optional, Set

from apps.users.models import User
from .connectors.salesforce_discovery import SalesforceEntitlementDiscovery

logger = logging.getLogger(__name__)


class SalesforceCloneService:
    """Clones a reference Salesforce user's Profile, Role, Licenses, PermSets, Queues & Territories."""

    def __init__(self, connector: Any) -> None:
        self.connector = connector
        self.discovery = SalesforceEntitlementDiscovery(connector)

    @staticmethod
    def _derive_names(target_email: str, first_name: str, last_name: str) -> tuple[str, str]:
        if first_name or last_name:
            return (first_name or "New").strip(), (last_name or "User").strip()
        local = target_email.split("@", 1)[0]
        tokens = [t for t in re.split(r"[._\-]+", local) if t]
        if len(tokens) >= 2:
            return tokens[0].capitalize(), " ".join(t.capitalize() for t in tokens[1:])
        return (tokens[0].capitalize() if tokens else "New"), "User"

    @staticmethod
    def _derive_alias(first_name: str, last_name: str) -> str:
        prefix = (first_name[:1] + re.sub(r"[^A-Za-z0-9]", "", last_name)[:7]).lower()
        return prefix or "sfuser"

    def _lookup_existing_target(self, target_email: str) -> Optional[Dict[str, Any]]:
        esc = self.connector._escape_soql(target_email.strip())
        recs = self.connector._query_all(
            f"SELECT Id, Email, Username, ProfileId, UserRoleId, IsActive FROM User WHERE Email = '{esc}' LIMIT 1"  # nosec B608
        )
        return recs[0] if recs else None

    def _existing_ids(self, soql: str, key: str) -> Set[str]:
        try:
            return {str(r[key]) for r in self.connector._query_all(soql) if r.get(key)}
        except Exception:
            return set()

    def clone_user(
        self,
        source_user: str,
        target_email: str,
        target_first_name: str = "",
        target_last_name: str = "",
        target_username: Optional[str] = None,
        dry_run: bool = True,
        exclude_categories: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Discover `source_user` entitlements and preview (`dry_run=True`) or apply onto `target_email`."""
        if not self.connector._get_access_token() or not self.connector.instance_url:
            return {"status": "failed", "error": "Missing Salesforce access_token or instance_url."}

        excluded = {c.lower() for c in (exclude_categories or [])}
        blueprint = self.discovery.discover_user_profile_bundle(source_user)
        src = blueprint["source_user"]

        if not target_first_name and not target_last_name:
            org_user = User.objects.filter(
                organization_id=self.connector.system.organization_id, email__iexact=target_email
            ).first()
            if org_user and org_user.name:
                parts = org_user.name.strip().split(" ", 1)
                target_first_name = parts[0]
                target_last_name = parts[1] if len(parts) > 1 else "User"

        first_name, last_name = self._derive_names(target_email, target_first_name, target_last_name)
        suffix = str((self.connector.system.config or {}).get("username_suffix") or "").strip()
        computed_username = target_username or f"{target_email.strip()}{suffix}"
        existing_target = self._lookup_existing_target(target_email)

        summary = {
            "profile": src["profile_name"],
            "user_role": src["user_role_name"],
            "feature_flags": list(src["feature_flags"].keys()),
            "custom_fields": src["custom_fields"],
            "permission_set_licenses": len(blueprint["permission_set_licenses"]),
            "package_licenses": len(blueprint["package_licenses"]),
            "permission_set_groups": len(blueprint["permission_set_groups"]),
            "permission_sets": len(blueprint["permission_sets"]),
            "public_groups_and_queues": len(blueprint["public_groups_and_queues"]),
            "territories": len(blueprint["territories"]),
        }

        if dry_run:
            return {
                "status": "dry_run",
                "dry_run": True,
                "operation": "update_and_clone" if existing_target else "create_and_clone",
                "source_user": src,
                "target_email": target_email,
                "target_username": existing_target["Username"] if existing_target else computed_username,
                "existing_target_user_id": existing_target["Id"] if existing_target else None,
                "summary": summary,
                "blueprint": blueprint,
            }

        user_fields: Dict[str, Any] = {
            "ProfileId": src["profile_id"],
            "IsActive": True,
            **src["locale_fields"],
            **src["feature_flags"],
            **({} if "custom_fields" in excluded else src["custom_fields"]),
        }
        if src.get("user_role_id") and "user_role" not in excluded:
            user_fields["UserRoleId"] = src["user_role_id"]

        base_sobj = f"{self.connector.instance_url}/services/data/v59.0/sobjects"
        headers = self.connector._get_headers()

        if existing_target:
            target_id = str(existing_target["Id"])
            resp = self.connector._http(
                "patch", f"{base_sobj}/User/{target_id}", headers=headers, json=user_fields, timeout=30
            )
            if not (200 <= resp.status_code < 300):
                return {"status": "failed", "error": f"Failed updating target User HTTP {resp.status_code}"}
            user_op = "updated"
        else:
            create_payload = {
                "FirstName": first_name,
                "LastName": last_name,
                "Alias": self._derive_alias(first_name, last_name),
                "Email": target_email.strip(),
                "Username": computed_username,
                "CommunityNickname": f"{first_name}.{last_name}.{abs(hash(target_email)) % 10000}"[:40],
                **user_fields,
            }
            resp = self.connector._http(
                "post", f"{base_sobj}/User", headers=headers, json=create_payload, timeout=30
            )
            if not (200 <= resp.status_code < 300):
                return {"status": "failed", "error": f"Failed creating target User HTTP {resp.status_code}"}
            target_id = str((resp.json() or {}).get("id") or "")
            user_op = "created"

        esc_tid = self.connector._escape_soql(target_id)
        applied: Dict[str, int] = {}
        errors: List[str] = []

        steps = [
            (
                "permission_set_licenses",
                "PermissionSetLicenseAssign",
                f"SELECT PermissionSetLicenseId FROM PermissionSetLicenseAssign WHERE AssigneeId = '{esc_tid}'" if existing_target else "",  # nosec B608
                "PermissionSetLicenseId",
                [
                    {"AssigneeId": target_id, "PermissionSetLicenseId": item["id"]}
                    for item in blueprint["permission_set_licenses"]
                ],
            ),
            (
                "package_licenses",
                "UserPackageLicense",
                f"SELECT PackageLicenseId FROM UserPackageLicense WHERE UserId = '{esc_tid}'" if existing_target else "",  # nosec B608
                "PackageLicenseId",
                [
                    {"UserId": target_id, "PackageLicenseId": item["package_license_id"]}
                    for item in blueprint["package_licenses"]
                ],
            ),
            (
                "permission_set_groups",
                "PermissionSetGroupAssignment",
                f"SELECT PermissionSetGroupId FROM PermissionSetGroupAssignment WHERE AssigneeId = '{esc_tid}'" if existing_target else "",  # nosec B608
                "PermissionSetGroupId",
                [
                    {"AssigneeId": target_id, "PermissionSetGroupId": item["id"]}
                    for item in blueprint["permission_set_groups"]
                ],
            ),
            (
                "permission_sets",
                "PermissionSetAssignment",
                f"SELECT PermissionSetId FROM PermissionSetAssignment WHERE AssigneeId = '{esc_tid}'" if existing_target else "",  # nosec B608
                "PermissionSetId",
                [
                    {"AssigneeId": target_id, "PermissionSetId": item["id"]}
                    for item in blueprint["permission_sets"]
                ],
            ),
            (
                "public_groups_and_queues",
                "GroupMember",
                f"SELECT GroupId FROM GroupMember WHERE UserOrGroupId = '{esc_tid}'" if existing_target else "",  # nosec B608
                "GroupId",
                [
                    {"UserOrGroupId": target_id, "GroupId": item["group_id"]}
                    for item in blueprint["public_groups_and_queues"]
                ],
            ),
            (
                "territories",
                "UserTerritory2Association",
                f"SELECT Territory2Id FROM UserTerritory2Association WHERE UserId = '{esc_tid}'" if existing_target else "",  # nosec B608
                "Territory2Id",
                [
                    {
                        "UserId": target_id,
                        "Territory2Id": item["territory2_id"],
                        **(
                            {"RoleInTerritory2": item["role_in_territory2"]}
                            if item.get("role_in_territory2")
                            else {}
                        ),
                    }
                    for item in blueprint["territories"]
                ],
            ),
        ]

        for cat_key, sobject_name, check_soql, id_field, rows in steps:
            if cat_key in excluded or not rows:
                applied[cat_key] = 0
                continue
            already = self._existing_ids(check_soql, id_field) if check_soql else set()
            count = 0
            for body in rows:
                if str(body[id_field]) in already:
                    continue
                aresp = self.connector._http(
                    "post", f"{base_sobj}/{sobject_name}", headers=headers, json=body, timeout=25
                )
                if 200 <= aresp.status_code < 300:
                    count += 1
                else:
                    errors.append(f"{sobject_name}({body[id_field]}): HTTP {aresp.status_code}")
            applied[cat_key] = count

        return {
            "status": "success" if not errors else "partial_success",
            "dry_run": False,
            "user_operation": user_op,
            "source_user_id": src["id"],
            "target_user_id": target_id,
            "target_email": target_email,
            "applied": applied,
            "errors": errors,
        }
