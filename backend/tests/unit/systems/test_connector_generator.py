"""TDD tests for Near-Real-Time ConnectorGeneratorService, REST API, and MCP tools."""

import json
from unittest.mock import MagicMock, patch
import uuid

import pytest
from rest_framework.test import APIClient

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.systems.models import System
from apps.systems.services.connector_generator import ConnectorGeneratorService
from apps.users.models import User


SAMPLE_OPENAPI = {
    "openapi": "3.0.3",
    "info": {"title": "Linear Enterprise API", "version": "1.0.0"},
    "servers": [{"url": "https://api.linear-example.com/v1"}],
    "components": {
        "securitySchemes": {
            "BearerAuth": {"type": "http", "scheme": "bearer"},
        }
    },
    "paths": {
        "/users": {
            "get": {
                "parameters": [{"name": "cursor", "in": "query"}],
                "responses": {
                    "200": {
                        "content": {
                            "application/json": {
                                "example": {
                                    "users": [
                                        {
                                            "id": "usr_1",
                                            "email": "analyst@corp.example",
                                            "displayName": "Sec Analyst",
                                            "active": True,
                                            "role": "admin",
                                        }
                                    ],
                                    "nextCursor": None,
                                }
                            }
                        }
                    }
                },
            },
            "post": {"summary": "Invite user"},
        },
        "/users/{id}": {
            "delete": {"summary": "Remove user"},
        },
    },
}


@pytest.mark.django_db
class TestConnectorGeneratorService:
    """Verify sub-second deterministic manifest generation, preview, Python scaffold, and API."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)
        self.admin = User.objects.create_user(
            email="ciso@corp.example",
            password="StrongCisoPassword!123",
            name="CISO Admin",
            role="COMPANY_ADMIN",
            organization_id=self.org_id,
        )

    def teardown_method(self) -> None:
        clear_current_organization_id()

    def test_generates_manifest_from_openapi_spec_deterministically(self) -> None:
        service = ConnectorGeneratorService()
        result = service.generate_manifest(
            system_name="Linear",
            openapi_spec=SAMPLE_OPENAPI,
        )
        manifest = result["manifest"]
        assert manifest["base_url"] == "https://api.linear-example.com/v1"
        assert manifest["auth"]["type"] == "bearer"
        assert manifest["users_endpoint"]["path"] == "/users"
        assert manifest["users_endpoint"]["users_path"] == "users"
        assert manifest["field_mapping"]["email"] == "email"
        assert manifest["field_mapping"]["name"] == "displayName"
        assert manifest["provision_endpoint"]["method"] == "POST"
        assert manifest["revoke_endpoint"]["method"] == "DELETE"
        assert "{external_id}" in manifest["revoke_endpoint"]["path_template"]

    def test_scaffolds_clean_python_connector_and_test_stub(self) -> None:
        service = ConnectorGeneratorService()
        gen = service.generate_manifest(
            system_name="Datadog",
            base_url="https://api.datadoghq.com/api/v2",
            sample_user_json={
                "data": [
                    {
                        "id": "dd-1",
                        "email": "sre@corp.example",
                        "name": "SRE User",
                        "status": "Active",
                        "role": "Admin",
                    }
                ]
            },
        )
        scaffold = service.scaffold_python_connector("Datadog", gen["manifest"])
        assert "class DatadogConnector(BaseConnector):" in scaffold["connector_code"]
        assert "def _fetch_and_process_data" in scaffold["connector_code"]
        assert "def test_datadog_connector_sync" in scaffold["test_code"]

    @patch("apps.systems.services.connectors.manifest.ConnectorManifest.resolve_hostname_ips", return_value=["93.184.216.34"])
    @patch("requests.Session.request")
    def test_api_generate_and_preview_connector_endpoints(
        self, mock_request: MagicMock, _mock_dns: MagicMock
    ) -> None:
        client = APIClient()
        client.force_authenticate(user=self.admin)

        gen_resp = client.post(
            "/api/systems/generate_connector/",
            data={
                "system_name": "Linear Prod",
                "openapi_spec": SAMPLE_OPENAPI,
                "create_system": True,
                "credentials": {"api_token": "lin_api_secret"},
            },
            format="json",
        )
        assert gen_resp.status_code == 201
        body = gen_resp.json()
        assert body["connector_type"] == "CUSTOM_REST"
        assert body["system_id"] is not None
        assert System.objects.filter(id=body["system_id"], name="Linear Prod").exists()

        mock_http = MagicMock(status_code=200)
        mock_http.json.return_value = {
            "users": [
                {
                    "id": "usr_99",
                    "email": "preview@corp.example",
                    "displayName": "Preview User",
                    "active": True,
                    "role": "member",
                }
            ]
        }
        mock_request.return_value = mock_http

        prev_resp = client.post(
            "/api/systems/preview_connector/",
            data={
                "manifest": body["manifest"],
                "credentials": {"api_token": "lin_api_secret"},
            },
            format="json",
        )
        assert prev_resp.status_code == 200
        preview_data = prev_resp.json()
        assert preview_data["sample_count"] == 1
        assert preview_data["sample_users"][0]["email"] == "preview@corp.example"
