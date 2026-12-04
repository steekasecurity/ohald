"""Declarative ConnectorManifest schema and SSRF URL validator."""

import ipaddress
import socket
import time
from typing import Any, Dict, List, Literal, Optional
from urllib.parse import quote, urlparse

from django.conf import settings
from pydantic import BaseModel, Field


class SSRFValidationError(ValueError):
    """Raised when a declarative connector URL violates SSRF or TLS policy."""


class AuthSpec(BaseModel):
    """Authentication configuration for declarative REST connectors."""

    type: Literal["bearer", "api_key_header", "basic", "oauth2_client_credentials"] = "bearer"
    token_field: str = "api_token"
    header_name: str = "X-API-Key"
    username_field: str = "username"
    password_field: str = "password"
    token_url: Optional[str] = None
    client_id_field: str = "client_id"
    client_secret_field: str = "client_secret"
    scope: Optional[str] = None


class PaginationSpec(BaseModel):
    """Pagination strategy for list endpoints."""

    strategy: Literal["none", "cursor", "page", "offset", "next_link"] = "none"
    param_name: str = "cursor"
    limit_param: Optional[str] = None
    page_size: int = 100
    next_cursor_path: Optional[str] = None
    next_link_path: Optional[str] = None


class UsersEndpointSpec(BaseModel):
    """Endpoint specification for listing users/identities."""

    path: str = "/users"
    method: Literal["GET", "POST"] = "GET"
    users_path: Optional[str] = None
    query_params: Dict[str, Any] = Field(default_factory=dict)
    pagination: PaginationSpec = Field(default_factory=PaginationSpec)


class FieldMappingSpec(BaseModel):
    """Dot-path mapping from vendor user object to Ohlad SystemUser fields."""

    id: str = "id"
    email: str = "email"
    name: str = "name"
    status: Optional[str] = "status"
    role: Optional[str] = "role"
    department: Optional[str] = None


class WriteEndpointSpec(BaseModel):
    """Declarative write template for near-real-time provisioning or revocation."""

    method: Literal["POST", "PUT", "PATCH", "DELETE"] = "POST"
    path_template: str
    json_body_template: Optional[Dict[str, Any]] = None


class ConnectorManifest(BaseModel):
    """Validated JSON manifest powering DeclarativeRESTConnector."""

    base_url: str
    auth: AuthSpec = Field(default_factory=AuthSpec)
    users_endpoint: UsersEndpointSpec = Field(default_factory=UsersEndpointSpec)
    field_mapping: FieldMappingSpec = Field(default_factory=FieldMappingSpec)
    test_path: Optional[str] = None
    provision_endpoint: Optional[WriteEndpointSpec] = None
    revoke_endpoint: Optional[WriteEndpointSpec] = None

    @staticmethod
    def resolve_hostname_ips(hostname: str) -> List[str]:
        """Resolve hostname to IP strings for SSRF inspection."""
        infos = socket.getaddrinfo(hostname, None)
        return list({info[4][0] for info in infos if info[4]})

    @classmethod
    def _check_ip_safety(cls, ip_str: str) -> None:
        addr = ipaddress.ip_address(ip_str.split("%")[0])
        if (
            addr.is_loopback
            or addr.is_private
            or addr.is_link_local
            or addr.is_multicast
            or addr.is_reserved
            or addr.is_unspecified
        ):
            raise SSRFValidationError(f"Blocked non-public target IP address: {ip_str}")

    @classmethod
    def validate_safe_url(cls, url: str, resolve_dns: bool = True) -> str:
        """Enforce HTTPS and block loopback/private/link-local SSRF targets."""
        parsed = urlparse(url)
        allow_private = bool(getattr(settings, "ALLOW_PRIVATE_CONNECTOR_URLS", False))

        if parsed.scheme != "https" and not (allow_private and parsed.scheme == "http"):
            raise SSRFValidationError(f"Connector URL must use https:// (got '{url}').")

        hostname = (parsed.hostname or "").strip().lower()
        if not hostname:
            raise SSRFValidationError("Connector URL is missing a valid hostname.")

        if allow_private:
            return url

        if hostname in {"localhost", "localhost.localdomain", "metadata.google.internal"} or hostname.endswith(
            (".internal", ".local", ".nip.io", ".sslip.io", ".xip.io")
        ):
            raise SSRFValidationError(f"Blocked restricted hostname: {hostname}")

        try:
            cls._check_ip_safety(hostname)
            return url
        except ValueError as exc:
            if isinstance(exc, SSRFValidationError):
                raise
            if not resolve_dns:
                return url
            # Hostname is a DNS name rather than an IP literal
            try:
                resolved_ips = cls.resolve_hostname_ips(hostname)
            except socket.gaierror as dns_err:
                raise SSRFValidationError(f"Unable to resolve hostname '{hostname}': {dns_err}") from dns_err
            for ip_str in resolved_ips:
                cls._check_ip_safety(ip_str)

        return url


def extract_dot_path(payload: Any, path: Optional[str]) -> Any:
    """Safely traverse nested dicts/lists via dot-separated path (e.g. 'data.items')."""
    if not path:
        return payload
    current = payload
    for part in path.split("."):
        if current is None:
            return None
        if isinstance(current, dict):
            current = current.get(part)
        elif isinstance(current, list) and part.isdigit():
            idx = int(part)
            current = current[idx] if 0 <= idx < len(current) else None
        else:
            return None
    return current


def render_template_dict(
    template: Optional[Dict[str, Any]], context: Dict[str, str]
) -> Optional[Dict[str, Any]]:
    """Substitute `{external_id}`, `{user_id}`, `{email}`, and `{role_or_group}` in JSON bodies."""
    if template is None:
        return None
    rendered: Dict[str, Any] = {}
    for key, val in template.items():
        if isinstance(val, str):
            rendered[key] = val.format(**context)
        elif isinstance(val, dict):
            rendered[key] = render_template_dict(val, context)
        else:
            rendered[key] = val
    return rendered


def render_url_path_template(path_template: str, context: Dict[str, str]) -> str:
    """Safely URL-encode all placeholder values in a write endpoint path template."""
    quoted_ctx = {k: quote(str(v), safe="") for k, v in context.items()}
    return path_template.format(**quoted_ctx)


def request_with_rate_limit_retry(
    session: Any, method: str, url: str, max_retries: int = 2, **kwargs: Any
) -> Any:
    """Execute session.safe_request with bounded Retry-After backoff on HTTP 429."""
    for attempt in range(max_retries + 1):
        resp = session.safe_request(method, url, **kwargs)
        if resp.status_code != 429 or attempt >= max_retries:
            return resp
        retry_hdr = (resp.headers or {}).get("Retry-After", "1")
        try:
            wait_sec = min(max(float(retry_hdr), 0.1), 5.0)
        except (TypeError, ValueError):
            wait_sec = 1.0
        time.sleep(wait_sec)
    return resp
