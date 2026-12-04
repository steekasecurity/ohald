"""Near-Real-Time ConnectorGeneratorService: OpenAPI/Sample JSON/SCIM -> Validated Manifest."""

import json
import logging
from typing import Any, Dict, Optional
from urllib.parse import urlparse

from django.conf import settings

from apps.systems.models import System
from apps.systems.services.connectors.declarative_rest import DeclarativeRESTConnector
from apps.systems.services.connectors.manifest import ConnectorManifest
from .openapi_introspector import (
    extract_auth_spec,
    extract_base_url,
    extract_example_payload,
    extract_pagination,
    extract_paths,
    infer_field_mapping,
    locate_user_array_and_record,
    parse_structured_input,
)
from .scaffolder import scaffold_python_connector_files

logger = logging.getLogger(__name__)


class ConnectorGeneratorService:
    """Generates and previews SSRF-safe declarative connectors in milliseconds."""

    def generate_manifest(
        self,
        system_name: str,
        base_url: Optional[str] = None,
        auth_type: Optional[str] = None,
        auth_config: Optional[Dict[str, Any]] = None,
        openapi_spec: Optional[Any] = None,
        sample_user_json: Optional[Any] = None,
        docs_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Deterministically synthesize a ConnectorManifest (with optional Gemini fallback)."""
        parsed_spec = parse_structured_input(openapi_spec)
        parsed_sample = parse_structured_input(sample_user_json)

        detected_base = (
            base_url
            or extract_base_url(parsed_spec)
            or f"https://api.{self._slug(system_name)}.com"
        )
        ConnectorManifest.validate_safe_url(detected_base, resolve_dns=False)

        inferred_auth = extract_auth_spec(parsed_spec)
        merged_auth: Dict[str, Any] = {"type": "bearer", "token_field": "api_token"}
        merged_auth.update(inferred_auth)
        if auth_type:
            merged_auth["type"] = auth_type
        if isinstance(auth_config, dict):
            merged_auth.update({k: v for k, v in auth_config.items() if v is not None and v != ""})

        users_path_url, get_op, post_op, delete_tpl = extract_paths(parsed_spec)
        pagination = extract_pagination(get_op)

        example_payload = parsed_sample or extract_example_payload(get_op)
        users_dot_path, sample_record = locate_user_array_and_record(example_payload)
        if pagination["strategy"] == "cursor" and isinstance(example_payload, dict):
            for key in ("nextCursor", "next_cursor", "cursor", "next_page_token"):
                if key in example_payload:
                    pagination["next_cursor_path"] = key
                    break

        field_mapping = infer_field_mapping(sample_record)

        if (
            not parsed_spec
            and not parsed_sample
            and docs_hint
            and getattr(settings, "AI_PROVIDER", "none") == "gemini"
        ):
            ai_manifest = self._refine_with_gemini(system_name, detected_base, docs_hint)
            if ai_manifest:
                validated = ConnectorManifest.model_validate(ai_manifest)
                return {
                    "connector_type": System.ConnectorType.CUSTOM_REST,
                    "manifest": validated.model_dump(),
                }

        raw_manifest: Dict[str, Any] = {
            "base_url": detected_base.rstrip("/"),
            "auth": merged_auth,
            "users_endpoint": {
                "path": users_path_url,
                "method": "GET",
                "users_path": users_dot_path,
                "pagination": pagination,
            },
            "field_mapping": field_mapping,
        }
        if post_op:
            raw_manifest["provision_endpoint"] = {
                "method": "POST",
                "path_template": users_path_url,
                "json_body_template": {
                    field_mapping["email"]: "{external_id}",
                    field_mapping.get("role") or "role": "{role_or_group}",
                },
            }
        if delete_tpl:
            raw_manifest["revoke_endpoint"] = {
                "method": "DELETE",
                "path_template": delete_tpl,
            }

        validated = ConnectorManifest.model_validate(raw_manifest)
        return {
            "connector_type": System.ConnectorType.CUSTOM_REST,
            "manifest": validated.model_dump(),
        }

    def preview_manifest(
        self, manifest: Dict[str, Any], credentials: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a read-only 1-page preview against a manifest without saving identities."""
        validated = ConnectorManifest.model_validate(manifest)
        ConnectorManifest.validate_safe_url(validated.base_url)
        ephemeral = System(
            name="Preview Ephemeral System",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CUSTOM_REST,
            status=System.SystemStatus.INACTIVE,
            credentials=json.dumps(credentials or {}),
            config={"manifest": validated.model_dump()},
        )
        users = DeclarativeRESTConnector(ephemeral).fetch_normalized_users(max_pages=1)
        return {"sample_count": len(users), "sample_users": users[:10]}

    def scaffold_python_connector(
        self, system_name: str, manifest: Dict[str, Any]
    ) -> Dict[str, str]:
        """Generate clean Python BaseConnector subclass + pytest stub."""
        return scaffold_python_connector_files(system_name, manifest)

    @staticmethod
    def _slug(name: str) -> str:
        return "".join(ch.lower() for ch in name if ch.isalnum()) or "vendor"

    def _refine_with_gemini(
        self, system_name: str, base_url: str, docs_hint: str
    ) -> Optional[Dict[str, Any]]:
        try:
            import vertexai
            from vertexai.generative_models import GenerativeModel

            project_id = getattr(settings, "VERTEX_PROJECT_ID", "")
            if not project_id:
                return None
            vertexai.init(
                project=project_id, location=getattr(settings, "VERTEX_LOCATION", "us-central1")
            )
            model = GenerativeModel(getattr(settings, "VERTEX_MODEL_NAME", "gemini-2.5-flash"))
            prompt = (
                f"Generate a valid JSON ConnectorManifest for '{system_name}' at base_url '{base_url}'. "
                f"Docs hint: {docs_hint[:1500]}. Return ONLY raw JSON."
            )
            resp = model.generate_content(prompt)
            parsed = urlparse(base_url)
            data = json.loads(resp.text.strip().strip("`").removeprefix("json"))
            data["base_url"] = f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/")
            return data
        except Exception as exc:
            logger.warning(f"Gemini manifest refinement skipped: {exc}")
            return None
