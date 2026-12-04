"""ServiceNow ITSM Table API provider with SSRF and credential-isolation guards."""

import logging
from typing import Tuple

from django.conf import settings

from apps.core.utils.http_safety import safe_http_request
from .base import BaseTicketingProvider

logger = logging.getLogger(__name__)


class ServiceNowProvider(BaseTicketingProvider):
    """Integrates with ServiceNow Incident Table API (`/api/now/table/incident`)."""

    def _resolve_credentials(self) -> Tuple[str, str, str]:
        cfg = self.config or {}
        cfg_url = str(cfg.get("instance_url") or cfg.get("base_url") or "").rstrip("/")
        env_url = str(getattr(settings, "SERVICENOW_INSTANCE_URL", "") or "").rstrip("/")

        if cfg_url and cfg_url != env_url:
            return (
                cfg_url,
                str(cfg.get("username") or ""),
                str(cfg.get("password") or ""),
            )
        return (
            cfg_url or env_url,
            str(cfg.get("username") or getattr(settings, "SERVICENOW_USERNAME", "") or ""),
            str(cfg.get("password") or getattr(settings, "SERVICENOW_PASSWORD", "") or ""),
        )

    def create_ticket(self, summary: str, description: str, priority: str = "High") -> str:
        instance_url, username, password = self._resolve_credentials()
        if not (instance_url and username and password):
            logger.warning("ServiceNow unconfigured; returning SN-UNCONFIGURED for '%s'", summary)
            return "SN-UNCONFIGURED"

        resp = safe_http_request(
            "post",
            f"{instance_url}/api/now/table/incident",
            auth=(username, password),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            json={"short_description": summary[:160], "description": description, "urgency": "1"},
            timeout=25,
        )
        resp.raise_for_status()
        return str((resp.json().get("result") or {}).get("number", "SN-UNKNOWN"))

    def get_ticket_status(self, ticket_id: str) -> str:
        instance_url, username, password = self._resolve_credentials()
        if not (instance_url and username and password) or ticket_id == "SN-UNCONFIGURED":
            return "UNCONFIGURED"

        resp = safe_http_request(
            "get",
            f"{instance_url}/api/now/table/incident",
            auth=(username, password),
            params={"sysparm_query": f"number={ticket_id}", "sysparm_limit": 1},
            timeout=20,
        )
        resp.raise_for_status()
        results = resp.json().get("result") or []
        return str(results[0].get("state", "UNKNOWN")) if results else "NOT_FOUND"
