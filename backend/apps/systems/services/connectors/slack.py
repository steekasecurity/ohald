"""Slack Web & SCIM Connector with channel invite/kick and Enterprise Grid SCIM offboarding."""

import json
import logging
from typing import Any, Dict, Optional, Tuple

from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from apps.core.utils.http_safety import safe_http_request
from apps.systems.models import System, SystemUser
from .base import BaseConnector

logger = logging.getLogger(__name__)


class SlackConnector(BaseConnector):
    """Synchronizes Slack workspace users/channels and executes channel or SCIM write actions."""

    def __init__(self, system: System) -> None:
        super().__init__(system)
        try:
            self.credentials = json.loads(self.system.credentials) if self.system.credentials else {}
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON credentials for system {self.system.name}")
            self.credentials = {}
        self.token = self.credentials.get("access_token")
        self.client = WebClient(token=self.token) if self.token else None

    def test_connection(self) -> bool:
        if not self.client:
            return False
        try:
            response = self.client.auth_test()
            return response.get("ok", False)
        except SlackApiError as exc:
            logger.error(f"Slack connection test failed for {self.system.name}: {exc.response['error']}")
            return False

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        if not self.client:
            raise ValueError("Missing access token")

        stats = {"users_synced": 0, "groups_synced": 0, "access_records_synced": 0}
        team = self.client.team_info().get("team", {})
        account = self.registry.register_account(
            system=self.system,
            account_id=team.get("id", "slack-workspace"),
            name=team.get("name", self.system.name),
        )

        user_map = {}
        for page in self.client.users_list(limit=100):
            for user in page.get("members", []):
                if user.get("deleted") or user.get("is_bot") or user["id"] == "USLACKBOT":
                    continue
                email = (user.get("profile") or {}).get("email")
                if not email:
                    continue
                sys_user = self.registry.register_user(
                    system=self.system,
                    account=account,
                    user_id=user["id"],
                    name=user.get("real_name", user.get("name")),
                    email=email,
                    status="active",
                    raw_data={
                        "is_admin": user.get("is_admin", False),
                        "is_owner": user.get("is_owner", False),
                        "is_primary_owner": user.get("is_primary_owner", False),
                        "is_restricted": user.get("is_restricted", False),
                        "is_ultra_restricted": user.get("is_ultra_restricted", False),
                    },
                )
                user_map[user["id"]] = sys_user
                stats["users_synced"] += 1

                if user.get("is_admin") or user.get("is_owner"):
                    role_name = (
                        "Primary Owner"
                        if user.get("is_primary_owner")
                        else ("Owner" if user.get("is_owner") else "Admin")
                    )
                    self.registry.register_access(
                        user=sys_user,
                        account=account,
                        resource_type="role",
                        resource_id=role_name,
                        access_level="admin",
                    )
                    stats["access_records_synced"] += 1

        for page in self.client.conversations_list(types="public_channel", limit=100):
            for channel in page.get("channels", []):
                stats["groups_synced"] += 1
                try:
                    members_resp = self.client.conversations_members(channel=channel["id"], limit=100)
                    for member_id in members_resp.get("members", []):
                        if member_id in user_map:
                            self.registry.register_access(
                                user=user_map[member_id],
                                account=account,
                                resource_type="channel",
                                resource_id=channel["name"],
                                access_level="member",
                                metadata={"channel_id": channel["id"]},
                            )
                            stats["access_records_synced"] += 1
                except SlackApiError as exc:
                    logger.warning(f"Could not sync members for {channel['name']}: {exc.response['error']}")
        return stats

    def _resolve_user_and_channel(
        self, external_id: str, role_or_group: str
    ) -> Tuple[Optional[str], Optional[str]]:
        assert self.client is not None
        uid: Optional[str] = external_id if external_id.startswith(("U", "W")) and "@" not in external_id else None
        if not uid:
            uid = (
                SystemUser.all_objects.filter(system=self.system, email__iexact=external_id)
                .values_list("user_id", flat=True)
                .first()
            )
        if not uid and "@" in external_id:
            lookup = self.client.users_lookupByEmail(email=external_id)
            uid = (lookup.get("user") or {}).get("id")

        clean_chan = role_or_group.lstrip("#").strip()
        if clean_chan.startswith(("C", "G")) and clean_chan.isupper():
            return uid, clean_chan
        chans_resp = self.client.conversations_list(types="public_channel,private_channel", limit=200)
        channels = chans_resp.get("channels", []) if isinstance(chans_resp, dict) else []
        for ch in channels:
            if ch.get("name") == clean_chan:
                return uid, ch.get("id")
        return uid, None

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self.client:
            return {"status": "failed", "error": "Missing Slack access_token."}
        try:
            uid, chan_id = self._resolve_user_and_channel(external_id, role_or_group)
            if not uid or not chan_id:
                return {
                    "status": "manual_required",
                    "error": f"Slack channel '{role_or_group}' or user '{external_id}' requires admin/SCIM action.",
                }
            self.client.conversations_invite(channel=chan_id, users=uid)
            return {"status": "success", "user_id": uid, "channel_id": chan_id}
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        if not self.client:
            return {"status": "failed", "error": "Missing Slack access_token."}
        try:
            if role_or_group in ("__ACCOUNT__", ""):
                uid, _ = self._resolve_user_and_channel(external_id, "")
                scim_token = self.credentials.get("scim_token") or (
                    self.token if (self.system.config or {}).get("scim_enabled") else None
                )
                if uid and scim_token:
                    resp = safe_http_request(
                        "delete",
                        f"https://api.slack.com/scim/v1/Users/{uid}",
                        headers={"Authorization": f"Bearer {scim_token}"},
                        timeout=25,
                    )
                    if 200 <= resp.status_code < 300:
                        return {"status": "success", "action": "scim_deactivated", "user_id": uid}
                return {
                    "status": "manual_required",
                    "error": "Slack workspace account deactivation requires Enterprise Grid SCIM or IDP_MAPPED SSO.",
                }
            uid, chan_id = self._resolve_user_and_channel(external_id, role_or_group)
            if not uid or not chan_id:
                return {"status": "manual_required", "error": f"Channel '{role_or_group}' not found."}
            self.client.conversations_kick(channel=chan_id, user=uid)
            return {"status": "success", "user_id": uid, "channel_id": chan_id}
        except Exception as exc:
            return {"status": "failed", "error": str(exc)}

    def ingest(self, data: Any, **kwargs: Any) -> Dict[str, Any]:
        raise NotImplementedError("Slack connector does not support ingestion.")
