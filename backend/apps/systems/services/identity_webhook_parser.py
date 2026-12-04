"""Signature verification and payload normalization for Identity Lifecycle Webhooks."""

import base64
import hashlib
import hmac
import json
import time
from typing import Any, Dict, Mapping

from apps.systems.models import System

_DISABLE_EVENTS = {
    "suspend_user",
    "delete_user",
    "user.suspended",
    "user.disabled",
    "user.deleted",
    "user.terminated",
    "user.offboarded",
    "user.deactivated",
}
_ENABLE_EVENTS = {
    "create_user",
    "unsuspend_user",
    "restore_user",
    "user.created",
    "user.enabled",
    "user.unsuspended",
    "user.activated",
}


def extract_webhook_secret(system: System) -> str:
    """Decrypt and extract `webhook_secret` or `channel_token` from `System.credentials`."""
    if not system.credentials:
        return ""
    try:
        creds = json.loads(system.credentials)
    except json.JSONDecodeError:
        return ""
    if not isinstance(creds, dict):
        return ""
    return str(creds.get("webhook_secret") or creds.get("channel_token") or "").strip()


def verify_identity_webhook_signature(
    system: System, raw_body: bytes, headers: Mapping[str, Any]
) -> bool:
    """Verify Google Workspace `X-Goog-Channel-Token` or HMAC-SHA256 `X-Ohlad-Signature`."""
    secret = extract_webhook_secret(system)
    if not secret:
        return False

    lower_headers = {str(k).lower(): str(v) for k, v in headers.items() if v is not None}

    goog_token = lower_headers.get("x-goog-channel-token", "")
    if goog_token and hmac.compare_digest(secret, goog_token):
        return True

    ohlad_sig = lower_headers.get("x-ohlad-signature", "")
    if ohlad_sig:
        parts = dict(
            item.split("=", 1) for item in ohlad_sig.split(",") if "=" in item
        )
        ts_str = parts.get("t", "")
        sig_hex = parts.get("v1", "")
        try:
            if not ts_str or not sig_hex or abs(time.time() - int(ts_str)) > 300:
                return False
        except ValueError:
            return False
        expected = hmac.new(
            secret.encode("utf-8"), f"{ts_str}.".encode("utf-8") + raw_body, hashlib.sha256
        ).hexdigest()
        return hmac.compare_digest(expected, sig_hex)

    hub_sig = lower_headers.get("x-hub-signature-256", "")
    if hub_sig.startswith("sha256="):
        expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, hub_sig.split("=", 1)[1])

    return False


def parse_identity_lifecycle_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize Google Workspace Admin Reports, Pub/Sub, Directory/SCIM, or generic IdP events."""
    data = dict(payload or {})
    msg = data.get("message")
    if isinstance(msg, dict) and msg.get("data"):
        try:
            decoded = base64.b64decode(str(msg["data"])).decode("utf-8")
            parsed_msg = json.loads(decoded)
            if isinstance(parsed_msg, dict):
                data = parsed_msg
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Invalid base64 or JSON Pub/Sub message payload.") from exc

    # 1. Google Workspace Admin SDK Reports Activity (`events: [...]`)
    if isinstance(data.get("events"), list) and data["events"]:
        ev = data["events"][0] or {}
        ev_name = str(ev.get("name") or "").strip()
        lower_ev = ev_name.lower()
        params = {
            str(p.get("name", "")).upper(): p.get("value")
            for p in (ev.get("parameters") or [])
            if isinstance(p, dict) and p.get("name")
        }
        email = str(
            params.get("USER_EMAIL")
            or data.get("actor", {}).get("email")
            or data.get("email")
            or ""
        ).strip().lower()
        if lower_ev in _DISABLE_EVENTS:
            is_active = False
        elif lower_ev in _ENABLE_EVENTS:
            is_active = True
        else:
            is_active = None
        return {
            "raw_event": ev_name or "GWS_EVENT",
            "email": email,
            "name": params.get("FULL_NAME") or params.get("USER_NAME"),
            "department": params.get("DEPARTMENT"),
            "title": params.get("TITLE"),
            "manager_email": params.get("MANAGER_EMAIL"),
            "is_active": True if is_active is None else is_active,
        }

    # 2. Google Workspace Directory User / SCIM User Resource
    if data.get("primaryEmail") or data.get("userName"):
        email = str(data.get("primaryEmail") or data.get("userName") or "").strip().lower()
        name_obj = data.get("name")
        full_name = (
            name_obj.get("fullName")
            if isinstance(name_obj, dict)
            else (str(name_obj) if name_obj else None)
        )
        orgs = data.get("organizations")
        org0 = orgs[0] if isinstance(orgs, list) and orgs and isinstance(orgs[0], dict) else {}
        suspended = bool(data.get("suspended", False)) or (data.get("active") is False)
        return {
            "raw_event": "SUSPEND_USER" if suspended else "UNSUSPEND_USER",
            "email": email,
            "name": full_name or data.get("displayName"),
            "department": org0.get("department") or data.get("department"),
            "title": org0.get("title") or data.get("title"),
            "manager_email": data.get("manager_email"),
            "is_active": not suspended,
        }

    # 3. Normalized Identity Event (`event` / `event_type` / `action`)
    raw_event = str(
        data.get("event") or data.get("event_type") or data.get("action") or "user.updated"
    ).strip()
    lower_ev = raw_event.lower()
    if lower_ev in _DISABLE_EVENTS:
        is_active = False
    elif lower_ev in _ENABLE_EVENTS:
        is_active = True
    else:
        is_active = bool(data.get("is_active", True))
    return {
        "raw_event": raw_event,
        "email": str(data.get("email") or "").strip().lower(),
        "name": data.get("name"),
        "department": data.get("department"),
        "title": data.get("title"),
        "manager_email": data.get("manager_email"),
        "is_active": is_active,
    }
