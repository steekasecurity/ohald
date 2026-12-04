"""Server-to-Server and OAuth2 token exchange helpers for Zoom, Entra ID, and Salesforce."""

import base64
import logging
from typing import Any, Dict, Optional

from apps.core.utils.http_safety import safe_http_request

logger = logging.getLogger(__name__)


def resolve_zoom_access_token(credentials: Dict[str, Any]) -> Optional[str]:
    """Return static `access_token` or mint a fresh Zoom Server-to-Server OAuth token."""
    if credentials.get("access_token"):
        return str(credentials["access_token"])
    account_id = credentials.get("account_id")
    client_id = credentials.get("client_id")
    client_secret = credentials.get("client_secret")
    if not (account_id and client_id and client_secret):
        return None
    basic = base64.b64encode(f"{client_id}:{client_secret}".encode("utf-8")).decode("ascii")
    try:
        resp = safe_http_request(
            "POST",
            "https://zoom.us/oauth/token",
            headers={"Authorization": f"Basic {basic}"},
            params={"grant_type": "account_credentials", "account_id": account_id},
            timeout=20,
        )
        if resp.status_code == 200:
            tok = (resp.json() or {}).get("access_token")
            if tok:
                credentials["access_token"] = tok
                return str(tok)
    except Exception as exc:
        logger.warning("Zoom S2S token exchange failed: %s", exc)
    return None


def resolve_entra_access_token(credentials: Dict[str, Any], config: Dict[str, Any] | None = None) -> Optional[str]:
    """Return static `access_token` or exchange Entra ID `client_credentials`."""
    if credentials.get("access_token"):
        return str(credentials["access_token"])
    tenant_id = credentials.get("tenant_id") or (config or {}).get("tenant_id")
    client_id = credentials.get("client_id")
    client_secret = credentials.get("client_secret")
    if not (tenant_id and client_id and client_secret):
        return None
    try:
        resp = safe_http_request(
            "POST",
            f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token",
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
                "scope": "https://graph.microsoft.com/.default",
            },
            timeout=20,
        )
        if resp.status_code == 200:
            tok = (resp.json() or {}).get("access_token")
            if tok:
                credentials["access_token"] = tok
                return str(tok)
    except Exception as exc:
        logger.warning("Entra ID client_credentials exchange failed: %s", exc)
    return None


def resolve_salesforce_access_token(credentials: Dict[str, Any]) -> Optional[str]:
    """Return static `access_token` or exchange Salesforce `refresh_token` / `client_credentials`."""
    if credentials.get("access_token"):
        return str(credentials["access_token"])
    client_id = credentials.get("client_id")
    client_secret = credentials.get("client_secret")
    refresh_token = credentials.get("refresh_token")
    login_url = (credentials.get("login_url") or credentials.get("instance_url") or "https://login.salesforce.com").rstrip("/")
    if not (client_id and client_secret):
        return None
    data: Dict[str, str] = {"client_id": str(client_id), "client_secret": str(client_secret)}
    if refresh_token:
        data["grant_type"] = "refresh_token"
        data["refresh_token"] = str(refresh_token)
    else:
        data["grant_type"] = "client_credentials"
    try:
        resp = safe_http_request("POST", f"{login_url}/services/oauth2/token", data=data, timeout=20)
        if resp.status_code == 200:
            payload = resp.json() or {}
            tok = payload.get("access_token")
            if tok:
                credentials["access_token"] = tok
                if payload.get("instance_url") and not credentials.get("instance_url"):
                    credentials["instance_url"] = payload["instance_url"]
                return str(tok)
    except Exception as exc:
        logger.warning("Salesforce OAuth token exchange failed: %s", exc)
    return None
