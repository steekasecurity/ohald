"""Atlassian Jira Cloud REST API v3 ticketing provider with SSRF & credential-exfiltration guards."""

import logging
from typing import Any, Dict, Tuple

from django.conf import settings

from apps.core.utils.http_safety import safe_http_request
from .base import BaseTicketingProvider

logger = logging.getLogger(__name__)


class JiraProvider(BaseTicketingProvider):
    """Creates and queries ITSM tickets via Jira Cloud REST API v3."""

    def _resolve_credentials(self) -> Tuple[str, str, str, str]:
        """Resolve `(base_url, email, api_token, project_key)` without leaking global tokens."""
        cfg = self.config or {}
        cfg_url = str(cfg.get("base_url") or cfg.get("url") or "").rstrip("/")
        env_url = str(getattr(settings, "JIRA_BASE_URL", "") or "").rstrip("/")

        if cfg_url and cfg_url != env_url:
            base_url = cfg_url
            email = str(cfg.get("user_email") or cfg.get("email") or "")
            token = str(cfg.get("api_token") or cfg.get("token") or "")
        else:
            base_url = cfg_url or env_url
            email = str(
                cfg.get("user_email")
                or cfg.get("email")
                or getattr(settings, "JIRA_USER_EMAIL", "")
                or ""
            )
            token = str(
                cfg.get("api_token")
                or cfg.get("token")
                or getattr(settings, "JIRA_API_TOKEN", "")
                or ""
            )

        project_key = str(
            cfg.get("project_key") or getattr(settings, "JIRA_PROJECT_KEY", "SEC") or "SEC"
        )
        return base_url, email, token, project_key

    def is_configured(self) -> bool:
        base_url, email, token, _ = self._resolve_credentials()
        return bool(base_url and email and token)

    @staticmethod
    def _adf_doc(text: str) -> Dict[str, Any]:
        return {
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": text[:4000]}],
                }
            ],
        }

    def create_ticket(self, summary: str, description: str, priority: str = "High") -> str:
        base_url, email, token, project_key = self._resolve_credentials()
        issue_type = (self.config or {}).get("issue_type", "Task")

        if not (base_url and email and token):
            logger.warning(
                "Jira credentials unconfigured; returning UNCONFIGURED marker for '%s'", summary
            )
            return "JIRA-UNCONFIGURED"

        payload = {
            "fields": {
                "project": {"key": project_key},
                "summary": summary[:250],
                "description": self._adf_doc(description),
                "issuetype": {"name": issue_type},
                "priority": {"name": priority},
            }
        }
        resp = safe_http_request(
            "post",
            f"{base_url}/rest/api/3/issue",
            auth=(email, token),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            json=payload,
            timeout=25,
        )
        resp.raise_for_status()
        return str(resp.json().get("key", "JIRA-UNKNOWN"))

    def get_ticket_status(self, ticket_id: str) -> str:
        base_url, email, token, _ = self._resolve_credentials()
        if not (base_url and email and token) or ticket_id == "JIRA-UNCONFIGURED":
            return "UNCONFIGURED"

        resp = safe_http_request(
            "get",
            f"{base_url}/rest/api/3/issue/{ticket_id}",
            auth=(email, token),
            headers={"Accept": "application/json"},
            timeout=20,
        )
        resp.raise_for_status()
        return str(((resp.json().get("fields") or {}).get("status") or {}).get("name", "UNKNOWN"))

    def add_comment(self, ticket_id: str, comment: str) -> bool:
        """Post an Atlassian Document Format verification comment onto a Jira issue."""
        base_url, email, token, _ = self._resolve_credentials()
        if not (base_url and email and token) or ticket_id == "JIRA-UNCONFIGURED":
            return False
        resp = safe_http_request(
            "post",
            f"{base_url}/rest/api/3/issue/{ticket_id}/comment",
            auth=(email, token),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            json={"body": self._adf_doc(comment)},
            timeout=20,
        )
        return 200 <= resp.status_code < 300
