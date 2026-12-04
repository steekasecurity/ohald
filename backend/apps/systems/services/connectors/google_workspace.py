"""Google Workspace Directory Connector (Users, Groups, and Custom Email Aliases)."""

import json
import logging
from typing import Any, Dict, List

from google.oauth2 import service_account
from googleapiclient.discovery import build

from apps.systems.models import System, SystemUser
from .base import BaseConnector

logger = logging.getLogger(__name__)


class GoogleWorkspaceConnector(BaseConnector):
    """Synchronizes and governs Google Workspace Directory users, groups, and custom aliases."""

    SCOPES = [
        "https://www.googleapis.com/auth/admin.directory.user",
        "https://www.googleapis.com/auth/admin.directory.user.alias",
        "https://www.googleapis.com/auth/admin.directory.group",
        "https://www.googleapis.com/auth/admin.directory.group.member",
    ]

    def __init__(self, system: System) -> None:
        super().__init__(system)
        try:
            self.credentials_info = json.loads(self.system.credentials or "{}")
        except json.JSONDecodeError:
            logger.error("Invalid JSON credentials for system %s", self.system.name)
            self.credentials_info = {}

        self.subject = (self.system.config or {}).get("subject_email")
        if not self.subject:
            logger.warning("Missing 'subject_email' in config for system %s", self.system.name)

    def _get_service(self):
        creds_payload = self.credentials_info.get("service_account_json") or self.credentials_info
        creds = service_account.Credentials.from_service_account_info(creds_payload, scopes=self.SCOPES)
        if self.subject:
            creds = creds.with_subject(self.subject)
        return build("admin", "directory_v1", credentials=creds)

    def test_connection(self) -> bool:
        """Test connectivity by listing 1 user from Google Admin Directory."""
        if not self.credentials_info:
            return False
        try:
            service = self._get_service()
            service.users().list(customer="my_customer", maxResults=1).execute()
            return True
        except Exception as exc:
            logger.error("Google Workspace connection test failed for %s: %s", self.system.name, exc)
            return False

    def list_user_aliases(self, user_key: str) -> List[str]:
        """List all Directory email aliases attached to `user_key`."""
        service = self._get_service()
        resp = service.users().aliases().list(userKey=user_key.strip().lower()).execute() or {}
        return [
            str(item.get("alias")).lower()
            for item in (resp.get("aliases") or [])
            if item.get("alias")
        ]

    def add_user_alias(self, user_key: str, alias_email: str) -> Dict[str, Any]:
        """Attach a custom Google Workspace alias (`users.aliases.insert`) to `user_key`."""
        primary = user_key.strip().lower()
        alias = alias_email.strip().lower()
        service = self._get_service()
        service.users().aliases().insert(userKey=primary, body={"alias": alias}).execute()
        return {"status": "success", "primary_email": primary, "alias_email": alias}

    def remove_user_alias(self, user_key: str, alias_email: str) -> Dict[str, Any]:
        """Remove a Google Workspace alias (`users.aliases.delete`) from `user_key`."""
        primary = user_key.strip().lower()
        alias = alias_email.strip().lower()
        service = self._get_service()
        service.users().aliases().delete(userKey=primary, alias=alias).execute()
        return {"status": "success", "primary_email": primary, "alias_email": alias}

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        """Synchronize Google Workspace users, aliases, groups, and group memberships."""
        if not self.credentials_info:
            raise ValueError("Missing credentials")

        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        service = self._get_service()
        users_request = service.users().list(customer="my_customer", projection="full")
        internal_domain = self.subject.split("@")[-1] if self.subject else None

        while users_request:
            users_response = users_request.execute()
            for user in users_response.get("users", []):
                email = user["primaryEmail"]
                is_external = bool(internal_domain and not email.endswith(f"@{internal_domain}"))
                manager_email = next(
                    (r.get("value") for r in user.get("relations", []) if r.get("type") == "manager"),
                    None,
                )
                aliases = user.get("aliases") or []
                sys_user = self.registry.register_user(
                    system=self.system,
                    account=None,
                    user_id=user["id"],
                    name=user.get("name", {}).get("fullName", email),
                    email=email,
                    status="suspended" if user.get("suspended") else "active",
                    last_login=user.get("lastLoginTime"),
                    raw_data={
                        "orgUnitPath": user.get("orgUnitPath"),
                        "manager_email": manager_email,
                        "relations": user.get("relations", []),
                        "aliases": aliases,
                        "is_external": is_external,
                    },
                )
                stats["users_synced"] += 1
                for alias in aliases:
                    self.registry.register_access(
                        user=sys_user,
                        account=None,
                        resource_type="alias",
                        resource_id=str(alias).lower(),
                        access_level="alias",
                    )
                    stats["access_records_synced"] += 1

            users_request = service.users().list_next(users_request, users_response)

        groups_request = service.groups().list(customer="my_customer")
        while groups_request:
            groups_response = groups_request.execute()
            for group in groups_response.get("groups", []):
                sys_group = self.registry.register_group(
                    system=self.system,
                    group_id=group["id"],
                    name=group.get("name") or group.get("email") or group["id"],
                )
                stats["groups_synced"] += 1
                members_request = service.members().list(groupKey=group["id"])
                while members_request:
                    members_response = members_request.execute()
                    for member in members_response.get("members", []):
                        if member["type"] == "USER":
                            member_user = SystemUser.all_objects.filter(
                                system=self.system, user_id=member["id"]
                            ).first()
                            if member_user:
                                sys_group.members.add(member_user)
                                self.registry.register_access(
                                    user=member_user,
                                    account=None,
                                    resource_type="group",
                                    resource_id=group["id"],
                                    access_level=member.get("role", "MEMBER"),
                                    metadata={"group_email": group.get("email")},
                                )
                                stats["access_records_synced"] += 1
                    members_request = service.members().list_next(members_request, members_response)
            groups_request = service.groups().list_next(groups_request, groups_response)

        return stats

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError("Google Workspace connector does not support ingestion.")

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Unsuspend account, attach custom `alias:<email>`, or add to Directory group."""
        if not self.credentials_info:
            return {"status": "failed", "error": "Missing Google Workspace service account credentials"}
        try:
            ent = (role_or_group or "").strip()
            if ent.lower().startswith("alias:"):
                return self.add_user_alias(external_id, ent.split(":", 1)[1])
            service = self._get_service()
            if ent == "__ACCOUNT__":
                service.users().update(userKey=external_id, body={"suspended": False}).execute()
                return {"status": "success", "action": "unsuspended", "external_id": external_id}
            service.members().insert(
                groupKey=ent, body={"email": external_id, "role": "MEMBER"}
            ).execute()
            return {"status": "success", "group": ent, "external_id": external_id}
        except Exception as exc:
            logger.error("Google Workspace provisioning failed for %s: %s", external_id, exc)
            return {"status": "failed", "error": str(exc)}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        """Suspend account (`__ACCOUNT__`), remove `alias:<email>`, or remove from Directory group."""
        if not self.credentials_info:
            return {"status": "failed", "error": "Missing Google Workspace service account credentials"}
        try:
            ent = (role_or_group or "").strip()
            if ent.lower().startswith("alias:"):
                return self.remove_user_alias(external_id, ent.split(":", 1)[1])
            service = self._get_service()
            if ent in ("__ACCOUNT__", ""):
                service.users().update(userKey=external_id, body={"suspended": True}).execute()
                return {"status": "success", "action": "suspended", "external_id": external_id}
            service.members().delete(groupKey=ent, memberKey=external_id).execute()
            return {"status": "success", "group": ent, "external_id": external_id}
        except Exception as exc:
            logger.error("Google Workspace revocation failed for %s: %s", external_id, exc)
            return {"status": "failed", "error": str(exc)}
