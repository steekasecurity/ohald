import logging
import ssl
import time
from typing import List, Optional, Union
import requests
from django.conf import settings
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

logger = logging.getLogger(__name__)


class SlackService:
    """
    Wrapper around slack_sdk.WebClient for bot interactions with verified TLS.
    """

    def __init__(self) -> None:
        ssl_context = ssl.create_default_context()
        if getattr(settings, "SLACK_SKIP_SSL_VERIFY", False):
            ssl_context.check_hostname = False
            ssl_context.verify_mode = ssl.CERT_NONE

        raw_token = getattr(settings, "SLACK_BOT_TOKEN", None)
        self._token = str(raw_token).strip() if raw_token else ""
        self.client = WebClient(
            token=self._token or None,
            ssl=ssl_context,
        )

    def download_file(self, file_url: str) -> bytes:
        """Downloads a private file from Slack after verifying Slack host and SSRF safety."""
        from urllib.parse import urlparse

        from apps.core.utils.http_safety import safe_http_request

        parsed = urlparse(file_url)
        host = (parsed.hostname or "").lower()
        if not (
            host == "slack.com"
            or host.endswith(".slack.com")
            or host.endswith(".slack-edge.com")
            or host.endswith(".slack-files.com")
        ):
            raise ValueError(f"Blocked non-Slack file download host: {host}")

        headers = {"Authorization": f"Bearer {settings.SLACK_BOT_TOKEN}"}
        try:
            response = safe_http_request("get", file_url, headers=headers, timeout=30)
            response.raise_for_status()
            return response.content
        except requests.exceptions.RequestException as e:
            logger.error(f"Error downloading file from Slack: {e}")
            raise

    def send_message(
        self,
        channel: Optional[str],
        text: str,
        thread_ts: Optional[str] = None,
        blocks: Optional[List[dict]] = None,
    ) -> dict:
        """Sends a message to a Slack channel or thread, with optional Block Kit blocks."""
        if not channel:
            logger.warning("Skipping Slack message send: no destination channel configured.")
            return {"ok": False, "skipped": True, "reason": "missing_channel"}
        if not self._token:
            logger.info("Slack bot token not configured; staging local thread reference for %s.", channel)
            return {
                "ok": False,
                "skipped": True,
                "reason": "slack_not_configured",
                "ts": thread_ts or f"{time.time():.6f}",
            }

        try:
            response = self.client.chat_postMessage(
                channel=channel,
                text=text,
                thread_ts=thread_ts,
                blocks=blocks,
            )
            return getattr(response, "data", response)
        except SlackApiError as e:
            logger.error(f"Slack API error sending message to {channel}: {e.response['error']}")
            raise

    def open_modal(self, trigger_id: str, view: dict) -> dict:
        """Opens a Slack modal."""
        try:
            response = self.client.views_open(trigger_id=trigger_id, view=view)
            return getattr(response, "data", response)
        except SlackApiError as e:
            logger.error(f"Slack API error opening modal: {e.response['error']}")
            raise

    def lookup_user_by_email(self, email: str) -> Optional[str]:
        """Looks up a Slack User ID by their email address."""
        if not self._token or not email:
            return None
        try:
            response = self.client.users_lookupByEmail(email=email)
            if response and response.get("ok"):
                user_info = response.get("user") or {}
                return user_info.get("id")
        except SlackApiError as e:
            logger.warning(f"Slack user lookup failed for {email}: {e.response['error']}")
        return None

    def update_view(self, view_id: str, view: dict) -> dict:
        """Updates an existing Slack view (modal)."""
        try:
            response = self.client.views_update(view_id=view_id, view=view)
            return getattr(response, "data", response)
        except SlackApiError as e:
            logger.error(f"Slack API error updating view: {e.response['error']}")
            raise

    def upload_file(
        self,
        channels: Union[str, List[str]],
        file: Union[str, bytes],
        title: str,
        thread_ts: Optional[str] = None,
    ) -> dict:
        """Uploads a file to Slack."""
        if not channels:
            logger.warning("Skipping Slack file upload: no destination channels configured.")
            return {"ok": False, "skipped": True, "reason": "missing_channel"}
        if not self._token:
            return {"ok": False, "skipped": True, "reason": "slack_not_configured"}

        try:
            upload_kwargs = {
                "file": file,
                "title": title,
                "thread_ts": thread_ts,
            }
            if isinstance(channels, list):
                upload_kwargs["channels"] = channels
            else:
                upload_kwargs["channel"] = channels

            response = self.client.files_upload_v2(**upload_kwargs)
            return getattr(response, "data", response)
        except SlackApiError as e:
            logger.error(f"Slack API error uploading file to {channels}: {e.response['error']}")
            raise
