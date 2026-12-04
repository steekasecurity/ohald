"""SSRF-safe HTTP session and request helpers blocking redirect-based metadata/internal pivots."""

from typing import Any
from urllib.parse import urljoin, urlparse

import requests

REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_SENSITIVE_REDIRECT_HEADERS = (
    "Authorization",
    "authorization",
    "PRIVATE-TOKEN",
    "private-token",
    "x-api-key",
    "X-Api-Key",
    "X-API-Key",
    "Api-Key",
)


def _get_manifest_validator():
    from apps.systems.services.connectors.manifest import ConnectorManifest, SSRFValidationError

    return ConnectorManifest, SSRFValidationError


class SafeHTTPSession(requests.Session):
    """`requests.Session` subclass enforcing SSRF validation on initial URLs and all redirects."""

    def request(
        self,
        method: str,
        url: str,
        *args: Any,
        resolve_dns: bool = False,
        max_redirects: int = 5,
        **kwargs: Any,
    ) -> requests.Response:
        """Issue an HTTP request with SSRF validation on every hop and cross-origin auth stripping."""
        manifest_cls, ssrf_err = _get_manifest_validator()
        current_url = manifest_cls.validate_safe_url(url, resolve_dns=resolve_dns)
        current_method = method.upper()
        kwargs["allow_redirects"] = False
        headers = dict(kwargs.pop("headers", None) or {})

        for _ in range(max_redirects + 1):
            resp = super().request(
                current_method, current_url, *args, headers=headers or None, **kwargs
            )
            status_code = getattr(resp, "status_code", 200)
            resp_headers = getattr(resp, "headers", None) or {}
            location = resp_headers.get("Location") or resp_headers.get("location")
            if status_code not in REDIRECT_STATUSES or not location:
                return resp

            next_url = urljoin(current_url, str(location))
            next_url = manifest_cls.validate_safe_url(next_url, resolve_dns=resolve_dns)

            if urlparse(next_url).hostname != urlparse(current_url).hostname:
                for hdr in _SENSITIVE_REDIRECT_HEADERS:
                    headers.pop(hdr, None)
                    self.headers.pop(hdr, None)
                self.auth = None
                kwargs.pop("auth", None)

            if status_code == 303 or (status_code in (301, 302) and current_method == "POST"):
                current_method = "GET"
                kwargs.pop("data", None)
                kwargs.pop("json", None)

            current_url = next_url

        raise ssrf_err(f"Exceeded maximum safe redirects ({max_redirects}) for {url}")

    def safe_request(
        self,
        method: str,
        url: str,
        *,
        resolve_dns: bool = True,
        max_redirects: int = 5,
        **kwargs: Any,
    ) -> requests.Response:
        """Explicit DNS-resolving SSRF-safe request helper for untrusted manifest URLs."""
        return self.request(
            method,
            url,
            resolve_dns=resolve_dns,
            max_redirects=max_redirects,
            **kwargs,
        )


def safe_http_request(
    method: str,
    url: str,
    *,
    resolve_dns: bool = False,
    max_redirects: int = 3,
    **kwargs: Any,
) -> requests.Response:
    """Stateless SSRF-safe HTTP helper compatible with `requests.<method>` mocks."""
    manifest_cls, ssrf_err = _get_manifest_validator()
    current_url = manifest_cls.validate_safe_url(url, resolve_dns=resolve_dns)
    current_method = method.lower()
    kwargs["allow_redirects"] = False
    headers = dict(kwargs.pop("headers", None) or {})

    for _ in range(max_redirects + 1):
        req_fn = getattr(requests, current_method)
        resp = req_fn(current_url, headers=headers or None, **kwargs)
        status_code = getattr(resp, "status_code", 200)
        resp_headers = getattr(resp, "headers", None) or {}
        location = resp_headers.get("Location") or resp_headers.get("location")
        if status_code not in REDIRECT_STATUSES or not location:
            return resp

        next_url = urljoin(current_url, str(location))
        next_url = manifest_cls.validate_safe_url(next_url, resolve_dns=resolve_dns)
        if urlparse(next_url).hostname != urlparse(current_url).hostname:
            for hdr in _SENSITIVE_REDIRECT_HEADERS:
                headers.pop(hdr, None)
            kwargs.pop("auth", None)
        if status_code == 303 or (status_code in (301, 302) and current_method == "post"):
            current_method = "get"
            kwargs.pop("data", None)
            kwargs.pop("json", None)
        current_url = next_url

    raise ssrf_err(f"Exceeded maximum safe redirects ({max_redirects}) for {url}")
