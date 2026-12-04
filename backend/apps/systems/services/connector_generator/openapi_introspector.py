"""Deterministic OpenAPI 3.x / Swagger 2.0 and JSON payload introspection helpers."""

import json
import re
from typing import Any, Dict, Optional, Tuple

import yaml

USER_PATH_CANDIDATES = (
    "/users",
    "/v1/users",
    "/v2/users",
    "/api/v1/users",
    "/members",
    "/accounts",
    "/identities",
    "/employees",
    "/scim/v2/Users",
)
LIMIT_PARAM_CANDIDATES = ("per_page", "limit", "page_size", "pagesize", "count", "top", "$top")


def parse_structured_input(raw: Any) -> Optional[Any]:
    """Parse dict/list or JSON/YAML string into Python data structures."""
    if raw is None:
        return None
    if isinstance(raw, (dict, list)):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return yaml.safe_load(raw)
    return None


def extract_base_url(spec: Optional[Any]) -> Optional[str]:
    """Extract primary server HTTPS URL from OpenAPI 3.x or Swagger 2.0 spec."""
    if not isinstance(spec, dict):
        return None
    servers = spec.get("servers") or []
    if servers and isinstance(servers[0], dict) and servers[0].get("url"):
        url = str(servers[0]["url"])
        if url.startswith("http"):
            return url
    if spec.get("host"):
        scheme = (spec.get("schemes") or ["https"])[0]
        base_path = spec.get("basePath", "")
        return f"{scheme}://{spec['host']}{base_path}"
    return None


def extract_auth_spec(spec: Optional[Any]) -> Dict[str, Any]:
    """Extract full AuthSpec dict (custom header name, OAuth2 tokenUrl/scopes, Basic, Bearer)."""
    if not isinstance(spec, dict):
        return {}
    schemes = (
        (spec.get("components") or {}).get("securitySchemes")
        or spec.get("securityDefinitions")
        or {}
    )
    for scheme in schemes.values():
        if not isinstance(scheme, dict):
            continue
        t = str(scheme.get("type", "")).lower()
        s = str(scheme.get("scheme", "")).lower()
        if t == "apikey":
            return {
                "type": "api_key_header",
                "header_name": str(scheme.get("name") or "X-API-Key"),
                "token_field": "api_key",
            }
        if t == "oauth2":
            flows = scheme.get("flows") or {}
            cc = flows.get("clientCredentials") or flows.get("application") or {}
            if not cc and isinstance(flows, dict):
                cc = next((v for v in flows.values() if isinstance(v, dict) and v.get("tokenUrl")), {})
            token_url = cc.get("tokenUrl") or scheme.get("tokenUrl")
            scopes = cc.get("scopes") or scheme.get("scopes") or {}
            scope_str = " ".join(scopes.keys()) if isinstance(scopes, dict) and scopes else None
            out: Dict[str, Any] = {"type": "oauth2_client_credentials"}
            if token_url:
                out["token_url"] = str(token_url)
            if scope_str:
                out["scope"] = scope_str
            return out
        if t == "http" and s == "basic" or t == "basic":
            return {"type": "basic"}
        if t == "http" and s == "bearer":
            return {"type": "bearer", "token_field": "api_token"}
    return {}


def extract_auth_type(spec: Optional[Any]) -> Optional[str]:
    """Return detected auth type string from securitySchemes, if any."""
    return extract_auth_spec(spec).get("type")


def extract_paths(
    spec: Optional[Any],
) -> Tuple[str, Dict[str, Any], Optional[Dict[str, Any]], Optional[str]]:
    """Identify user list GET path, optional POST provision op, and DELETE revoke template."""
    if not isinstance(spec, dict) or not isinstance(spec.get("paths"), dict):
        return "/users", {}, None, None
    paths: Dict[str, Any] = spec["paths"]
    chosen_path = "/users"
    for cand in USER_PATH_CANDIDATES:
        if cand in paths:
            chosen_path = cand
            break
    else:
        for p, ops in paths.items():
            if isinstance(ops, dict) and "get" in ops and any(
                k in p.lower() for k in ("user", "member", "account", "identit")
            ):
                chosen_path = p
                break

    ops = paths.get(chosen_path) or {}
    get_op = ops.get("get") or {}
    post_op = ops.get("post")
    delete_tpl: Optional[str] = None
    nested_tpl: Optional[str] = None

    for p, p_ops in paths.items():
        if not (p.startswith(chosen_path + "/{") and isinstance(p_ops, dict) and "delete" in p_ops):
            continue
        placeholders = re.findall(r"\{([^}]+)\}", p[len(chosen_path) :])
        if len(placeholders) == 1:
            delete_tpl = f"{chosen_path}/{{external_id}}"
        elif len(placeholders) >= 2:
            replaced = p[len(chosen_path) :]
            replaced = replaced.replace(f"{{{placeholders[0]}}}", "{user_id}", 1)
            replaced = replaced.replace(f"{{{placeholders[1]}}}", "{role_or_group}", 1)
            nested_tpl = f"{chosen_path}{replaced}"

    return chosen_path, get_op, post_op, (nested_tpl or delete_tpl)


def extract_pagination(get_op: Dict[str, Any]) -> Dict[str, Any]:
    """Infer pagination strategy and limit_param from OpenAPI query parameters."""
    params = get_op.get("parameters") or []
    names = {
        str(p.get("name", "")).lower(): str(p.get("name", ""))
        for p in params
        if isinstance(p, dict)
    }
    limit_param = next((names[c] for c in LIMIT_PARAM_CANDIDATES if c in names), None)

    if "cursor" in names or "page_token" in names:
        raw_name = names.get("cursor") or names.get("page_token", "cursor")
        pag: Dict[str, Any] = {
            "strategy": "cursor",
            "param_name": raw_name,
            "next_cursor_path": "next_cursor",
        }
    elif "page" in names:
        pag = {"strategy": "page", "param_name": names["page"], "page_size": 100}
    elif "offset" in names:
        pag = {"strategy": "offset", "param_name": names["offset"], "page_size": 100}
    else:
        pag = {"strategy": "none", "param_name": "cursor"}

    if limit_param:
        pag["limit_param"] = limit_param
    return pag


def extract_example_payload(get_op: Dict[str, Any]) -> Optional[Any]:
    """Extract application/json response example from OpenAPI GET 200 operation."""
    resps = get_op.get("responses") or {}
    ok = resps.get("200") or resps.get(200) or {}
    json_media = ((ok.get("content") or {}).get("application/json")) or {}
    return json_media.get("example")


def locate_user_array_and_record(payload: Any) -> Tuple[Optional[str], Dict[str, Any]]:
    """Locate the array dot-path and a representative user object from sample JSON."""
    if isinstance(payload, list) and payload and isinstance(payload[0], dict):
        return None, payload[0]
    if isinstance(payload, dict):
        for key in ("users", "members", "data", "items", "Resources", "results", "value"):
            val = payload.get(key)
            if isinstance(val, list) and val and isinstance(val[0], dict):
                return key, val[0]
            if isinstance(val, dict):
                for sub in ("items", "users", "members"):
                    sub_val = val.get(sub)
                    if isinstance(sub_val, list) and sub_val and isinstance(sub_val[0], dict):
                        return f"{key}.{sub}", sub_val[0]
        return None, payload
    return None, {}


def infer_field_mapping(record: Dict[str, Any]) -> Dict[str, Any]:
    """Infer id, email, name, status, and role keys from a sample user dictionary."""

    def pick(candidates: Tuple[str, ...], default: str) -> str:
        for cand in candidates:
            if cand in record:
                return cand
        return default

    return {
        "id": pick(("id", "user_id", "member_id", "uid", "accountId"), "id"),
        "email": pick(("email", "primaryEmail", "workEmail", "mail", "userName"), "email"),
        "name": pick(("name", "fullName", "full_name", "displayName", "login"), "name"),
        "status": pick(("status", "state", "active"), "status"),
        "role": pick(("role", "role_name", "access_level", "userType"), "role"),
    }
