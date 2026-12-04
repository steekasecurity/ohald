"""Universal SSRF-safe DeclarativeRESTConnector driven by JSON ConnectorManifest."""

import logging
import time
from typing import Any, Dict, List, Optional

from django.db import models

from apps.core.utils.http_safety import SafeHTTPSession
from apps.systems.models import System, SystemUser
from .base import BaseConnector
from .manifest import (
    ConnectorManifest,
    WriteEndpointSpec,
    extract_dot_path,
    render_template_dict,
    render_url_path_template,
    request_with_rate_limit_retry,
)

logger = logging.getLogger(__name__)


class DeclarativeRESTConnector(BaseConnector):
    """Executes pull sync, preview, provisioning, and revocation from a ConnectorManifest."""

    MAX_PAGES = 50

    def __init__(self, system: System) -> None:
        super().__init__(system)
        raw_manifest = (self.system.config or {}).get("manifest") or {}
        self.manifest: Optional[ConnectorManifest] = (
            ConnectorManifest.model_validate(raw_manifest) if raw_manifest else None
        )
        self.session = SafeHTTPSession()
        self._oauth_token: Optional[str] = None
        self._oauth_expires_at: float = 0.0

    def _validate_credentials(self) -> bool:
        return bool(self.manifest and self.credentials)

    def _build_url(self, path_or_url: str) -> str:
        if path_or_url.startswith(("https://", "http://")):
            return ConnectorManifest.validate_safe_url(path_or_url)
        assert self.manifest is not None
        base = self.manifest.base_url.rstrip("/")
        rel = path_or_url if path_or_url.startswith("/") else f"/{path_or_url}"
        return ConnectorManifest.validate_safe_url(f"{base}{rel}")

    def _apply_auth(self) -> None:
        assert self.manifest is not None
        auth = self.manifest.auth
        if auth.type == "bearer":
            token = (
                self.credentials.get(auth.token_field)
                or self.credentials.get("token")
                or self.credentials.get("api_token")
            )
            if not token:
                raise ValueError(f"Missing bearer token field '{auth.token_field}'")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
        elif auth.type == "api_key_header":
            key = (
                self.credentials.get(auth.token_field)
                or self.credentials.get("api_key")
                or self.credentials.get("token")
            )
            if not key:
                raise ValueError(f"Missing API key field '{auth.token_field}'")
            self.session.headers.update({auth.header_name: str(key)})
        elif auth.type == "basic":
            self.session.auth = (
                self.credentials.get(auth.username_field, ""),
                self.credentials.get(auth.password_field, ""),
            )
        elif auth.type == "oauth2_client_credentials":
            now = time.monotonic()
            if self._oauth_token and now < self._oauth_expires_at:
                self.session.headers.update({"Authorization": f"Bearer {self._oauth_token}"})
                return
            if not auth.token_url:
                raise ValueError("oauth2_client_credentials requires auth.token_url")
            token_url = ConnectorManifest.validate_safe_url(auth.token_url)
            data: Dict[str, Any] = {
                "grant_type": "client_credentials",
                "client_id": self.credentials.get(auth.client_id_field, ""),
                "client_secret": self.credentials.get(auth.client_secret_field, ""),
            }
            if auth.scope:
                data["scope"] = auth.scope
            resp = request_with_rate_limit_retry(self.session, "POST", token_url, data=data, timeout=20)
            resp.raise_for_status()
            tok_json = resp.json()
            self._oauth_token = tok_json.get("access_token")
            self._oauth_expires_at = now + max(int(tok_json.get("expires_in") or 3600) - 30, 30)
            self.session.headers.update({"Authorization": f"Bearer {self._oauth_token}"})

    def test_connection(self) -> bool:
        if not self._validate_credentials():
            return False
        assert self.manifest is not None
        try:
            self._apply_auth()
            path = self.manifest.test_path or self.manifest.users_endpoint.path
            resp = request_with_rate_limit_retry(
                self.session, "GET", self._build_url(path), timeout=20
            )
            return 200 <= resp.status_code < 300
        except Exception as exc:
            logger.error(f"Declarative connection test failed for {self.system.name}: {exc}")
            return False

    def fetch_normalized_users(self, max_pages: Optional[int] = None) -> List[Dict[str, Any]]:
        """Fetch and normalize user dicts without mutating DB (used by both sync and preview)."""
        if not self.manifest:
            raise ValueError("Connector manifest is missing from system.config['manifest'].")
        self._apply_auth()

        ep = self.manifest.users_endpoint
        pag = ep.pagination
        mapping = self.manifest.field_mapping
        url: Optional[str] = self._build_url(ep.path)
        params: Dict[str, Any] = dict(ep.query_params)
        if pag.limit_param:
            params[pag.limit_param] = pag.page_size

        page_num = 1
        offset = 0
        normalized: List[Dict[str, Any]] = []
        limit_pages = max_pages or self.MAX_PAGES

        for _ in range(limit_pages):
            if not url:
                break
            if pag.strategy == "page":
                params[pag.param_name] = page_num
            elif pag.strategy == "offset":
                params[pag.param_name] = offset

            resp = request_with_rate_limit_retry(
                self.session, ep.method, url, params=params, timeout=30
            )
            resp.raise_for_status()
            payload = resp.json()
            raw_items = extract_dot_path(payload, ep.users_path)
            if isinstance(raw_items, dict):
                raw_items = [raw_items]
            if not isinstance(raw_items, list) or not raw_items:
                break

            for item in raw_items:
                uid = extract_dot_path(item, mapping.id) or extract_dot_path(item, mapping.email)
                email = extract_dot_path(item, mapping.email)
                if not uid or not email:
                    continue
                status_val = extract_dot_path(item, mapping.status) if mapping.status else "active"
                role_val = extract_dot_path(item, mapping.role) if mapping.role else "member"
                normalized.append({
                    "user_id": str(uid),
                    "email": str(email),
                    "name": str(extract_dot_path(item, mapping.name) or email),
                    "status": str(status_val) if status_val is not None else "active",
                    "role": str(role_val) if role_val else "member",
                    "department": extract_dot_path(item, mapping.department) if mapping.department else None,
                    "raw": item,
                })

            if pag.strategy == "none":
                break
            if pag.strategy == "cursor":
                nxt = extract_dot_path(payload, pag.next_cursor_path)
                if not nxt:
                    break
                params[pag.param_name] = nxt
            elif pag.strategy == "next_link":
                nxt_link = extract_dot_path(payload, pag.next_link_path)
                url = self._build_url(nxt_link) if nxt_link else None
                params = {}
            elif pag.strategy == "page":
                if len(raw_items) < pag.page_size:
                    break
                page_num += 1
            elif pag.strategy == "offset":
                if len(raw_items) < pag.page_size:
                    break
                offset += len(raw_items)

        return normalized

    def _fetch_and_process_data(self) -> Dict[str, Any]:
        records = self.fetch_normalized_users()
        for rec in records:
            sys_user = self.registry.register_user(
                system=self.system, account=None, user_id=rec["user_id"],
                name=rec["name"], email=rec["email"], status=rec["status"], raw_data=rec["raw"],
            )
            if rec.get("department") or rec.get("role"):
                sys_user.department, sys_user.role = rec.get("department"), rec.get("role")
                sys_user.save(update_fields=["department", "role"])
            self.registry.register_access(
                user=sys_user, account=None, resource_type="role",
                resource_id=rec["role"], access_level=rec["role"],
            )
        return {"users_synced": len(records), "access_records_synced": len(records)}

    def _build_write_context(self, external_id: str, role_or_group: str) -> Dict[str, str]:
        sys_user = (
            SystemUser.all_objects.filter(system=self.system)
            .filter(models.Q(email__iexact=external_id) | models.Q(user_id=external_id))
            .first()
        ) if self.system.pk else None
        return {
            "external_id": external_id,
            "user_id": sys_user.user_id if sys_user else external_id,
            "email": sys_user.email if sys_user else external_id,
            "role_or_group": role_or_group,
            "entitlement": role_or_group,
        }

    def _run_write_spec(
        self, spec: Optional[WriteEndpointSpec], external_id: str, role_or_group: str
    ) -> Dict[str, Any]:
        if not self.manifest or not spec:
            return {
                "status": "manual_required",
                "error": f"No declarative write endpoint configured on {self.system.name}",
            }
        self._apply_auth()
        ctx = self._build_write_context(external_id, role_or_group)
        path = render_url_path_template(spec.path_template, ctx)
        body = render_template_dict(spec.json_body_template, ctx)
        resp = request_with_rate_limit_retry(
            self.session, spec.method, self._build_url(path), json=body, timeout=25
        )
        if 200 <= resp.status_code < 300:
            return {"status": "success", "http_status": resp.status_code}
        return {"status": "failed", "error": f"HTTP {resp.status_code}: {resp.text[:200]}"}

    def _execute_direct_provisioning(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        return self._run_write_spec(
            self.manifest.provision_endpoint if self.manifest else None, external_id, role_or_group
        )

    def _execute_direct_revocation(self, external_id: str, role_or_group: str) -> Dict[str, Any]:
        return self._run_write_spec(
            self.manifest.revoke_endpoint if self.manifest else None, external_id, role_or_group
        )
