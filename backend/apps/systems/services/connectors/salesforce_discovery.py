"""Dynamic Salesforce Org SObject & User Entitlement Discovery Service."""

import logging
import re
from typing import Any, Dict, List, Set

logger = logging.getLogger(__name__)

_SAFE_FIELD_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

STANDARD_USER_FEATURE_FLAGS = (
    "UserPermissionsMarketingUser",
    "UserPermissionsOfflineUser",
    "UserPermissionsKnowledgeUser",
    "UserPermissionsInteractionUser",
    "UserPermissionsSupportUser",
    "ForecastEnabled",
    "CallCenterId",
)

LOCALE_DEFAULTS = {
    "TimeZoneSidKey": "America/Los_Angeles",
    "LocaleSidKey": "en_US",
    "EmailEncodingKey": "UTF-8",
    "LanguageLocaleKey": "en_US",
}


class SalesforceEntitlementDiscovery:
    """Introspects a Salesforce org's enabled SObjects, custom User fields, and user entitlements."""

    def __init__(self, connector: Any) -> None:
        self.connector = connector

    def discover_available_sobjects(self) -> Set[str]:
        """Inspect `/sobjects` so queries skip features disabled in this Salesforce edition."""
        url = f"{self.connector.instance_url}/services/data/v59.0/sobjects"
        try:
            resp = self.connector._http("get", url, headers=self.connector._get_headers(), timeout=25)
            if resp.status_code != 200:
                return set()
            data = resp.json()
            if not isinstance(data, dict) or not isinstance(data.get("sobjects"), list):
                return set()
            return {
                str(item.get("name"))
                for item in data["sobjects"]
                if isinstance(item, dict) and item.get("name")
            }
        except (StopIteration, Exception):
            return set()

    def discover_custom_user_fields(self) -> List[str]:
        """Inspect `/sobjects/User/describe` to discover writable custom `__c` entitlement fields."""
        url = f"{self.connector.instance_url}/services/data/v59.0/sobjects/User/describe"
        try:
            resp = self.connector._http("get", url, headers=self.connector._get_headers(), timeout=25)
            if resp.status_code != 200:
                return []
            data = resp.json()
            if not isinstance(data, dict) or not isinstance(data.get("fields"), list):
                return []
            fields: List[str] = []
            for f in data["fields"]:
                if not isinstance(f, dict):
                    continue
                fname = str(f.get("name") or "")
                if (
                    f.get("custom")
                    and fname.endswith("__c")
                    and f.get("createable")
                    and f.get("updateable")
                    and _SAFE_FIELD_RE.match(fname)
                ):
                    fields.append(fname)
            return sorted(fields)
        except (StopIteration, Exception):
            return []

    def discover_user_profile_bundle(self, source_identifier: str) -> Dict[str, Any]:
        """Discover all cloneable elements & entitlements assigned to `source_identifier`."""
        enabled = self.discover_available_sobjects()
        custom_fields = self.discover_custom_user_fields()

        select_cols = [
            "Id",
            "Name",
            "Email",
            "Username",
            "ProfileId",
            "Profile.Name",
            "UserRoleId",
            "UserRole.Name",
            *LOCALE_DEFAULTS.keys(),
            *STANDARD_USER_FEATURE_FLAGS,
            *custom_fields,
        ]
        escaped = self.connector._escape_soql(source_identifier.strip())
        where_clause = (
            f"Id = '{escaped}'"
            if source_identifier.startswith("005") and source_identifier.isalnum()
            else f"Email = '{escaped}'"
        )
        soql = f"SELECT {', '.join(select_cols)} FROM User WHERE {where_clause} LIMIT 1"  # nosec B608
        records = self.connector._query_all(soql)
        if not records:
            raise ValueError(f"Source Salesforce user '{source_identifier}' not found.")

        src = records[0]
        uid = str(src["Id"])
        esc_uid = self.connector._escape_soql(uid)

        feature_flags = {
            flag: src.get(flag)
            for flag in STANDARD_USER_FEATURE_FLAGS
            if src.get(flag) is not None and src.get(flag) is not False
        }
        discovered_custom_values = {
            cf: src.get(cf)
            for cf in custom_fields
            if src.get(cf) not in (None, False, "")
        }
        locale_fields = {
            k: src.get(k) or default_val for k, default_val in LOCALE_DEFAULTS.items()
        }

        ps_licenses: List[Dict[str, Any]] = []
        if not enabled or "PermissionSetLicenseAssign" in enabled:
            for r in self._safe_query(
                "SELECT PermissionSetLicenseId, PermissionSetLicense.DeveloperName, "  # nosec B608
                f"PermissionSetLicense.MasterLabel FROM PermissionSetLicenseAssign WHERE AssigneeId = '{esc_uid}'"
            ):
                meta = r.get("PermissionSetLicense") or {}
                ps_licenses.append(
                    {
                        "id": r["PermissionSetLicenseId"],
                        "developer_name": meta.get("DeveloperName"),
                        "master_label": meta.get("MasterLabel"),
                    }
                )

        pkg_licenses: List[Dict[str, Any]] = []
        if not enabled or "UserPackageLicense" in enabled:
            for r in self._safe_query(
                "SELECT PackageLicenseId, PackageLicense.NamespacePrefix "  # nosec B608
                f"FROM UserPackageLicense WHERE UserId = '{esc_uid}'"
            ):
                pkg_licenses.append(
                    {
                        "package_license_id": r["PackageLicenseId"],
                        "namespace_prefix": (r.get("PackageLicense") or {}).get("NamespacePrefix"),
                    }
                )

        ps_groups: List[Dict[str, Any]] = []
        if not enabled or "PermissionSetGroupAssignment" in enabled:
            for r in self._safe_query(
                "SELECT PermissionSetGroupId, PermissionSetGroup.DeveloperName, "  # nosec B608
                f"PermissionSetGroup.MasterLabel FROM PermissionSetGroupAssignment WHERE AssigneeId = '{esc_uid}'"
            ):
                meta = r.get("PermissionSetGroup") or {}
                ps_groups.append(
                    {
                        "id": r["PermissionSetGroupId"],
                        "developer_name": meta.get("DeveloperName"),
                        "master_label": meta.get("MasterLabel"),
                    }
                )

        perm_sets: List[Dict[str, Any]] = []
        for r in self._safe_query(
            "SELECT PermissionSetId, PermissionSet.Id, PermissionSet.Name, PermissionSet.Label "  # nosec B608
            f"FROM PermissionSetAssignment WHERE AssigneeId = '{esc_uid}' "
            "AND IsOwnedByProfile = false AND PermissionSetGroupId = null"
        ):
            ps = r.get("PermissionSet") or {}
            ps_id = r.get("PermissionSetId") or ps.get("Id")
            perm_sets.append(
                {
                    "id": ps_id,
                    "name": ps.get("Name"),
                    "label": ps.get("Label") or ps.get("Name"),
                }
            )

        groups_and_queues: List[Dict[str, Any]] = []
        if not enabled or "GroupMember" in enabled:
            for r in self._safe_query(
                "SELECT GroupId, Group.Name, Group.DeveloperName, Group.Type "  # nosec B608
                f"FROM GroupMember WHERE UserOrGroupId = '{esc_uid}' "
                "AND Group.Type IN ('Regular', 'Queue')"
            ):
                grp = r.get("Group") or {}
                groups_and_queues.append(
                    {
                        "group_id": r["GroupId"],
                        "name": grp.get("Name") or grp.get("DeveloperName") or r["GroupId"],
                        "developer_name": grp.get("DeveloperName"),
                        "group_type": grp.get("Type") or "Regular",
                    }
                )

        territories: List[Dict[str, Any]] = []
        if "UserTerritory2Association" in enabled:
            for r in self._safe_query(
                "SELECT Territory2Id, Territory2.Name, RoleInTerritory2 "  # nosec B608
                f"FROM UserTerritory2Association WHERE UserId = '{esc_uid}'"
            ):
                territories.append(
                    {
                        "territory2_id": r["Territory2Id"],
                        "name": (r.get("Territory2") or {}).get("Name"),
                        "role_in_territory2": r.get("RoleInTerritory2"),
                    }
                )

        return {
            "enabled_sobjects": sorted(enabled),
            "discovered_custom_fields": custom_fields,
            "source_user": {
                "id": uid,
                "name": src.get("Name"),
                "email": src.get("Email"),
                "username": src.get("Username"),
                "profile_id": src.get("ProfileId"),
                "profile_name": (src.get("Profile") or {}).get("Name"),
                "user_role_id": src.get("UserRoleId"),
                "user_role_name": (src.get("UserRole") or {}).get("Name"),
                "locale_fields": locale_fields,
                "feature_flags": feature_flags,
                "custom_fields": discovered_custom_values,
            },
            "permission_set_licenses": ps_licenses,
            "package_licenses": pkg_licenses,
            "permission_set_groups": ps_groups,
            "permission_sets": perm_sets,
            "public_groups_and_queues": groups_and_queues,
            "territories": territories,
        }

    def _safe_query(self, soql: str) -> List[Dict[str, Any]]:
        try:
            return self.connector._query_all(soql)
        except Exception as exc:
            logger.debug("Optional Salesforce discovery query skipped (%s): %s", soql, exc)
            return []
