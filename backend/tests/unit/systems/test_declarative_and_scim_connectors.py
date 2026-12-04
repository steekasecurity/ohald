"""TDD unit tests for SSRF-safe DeclarativeRESTConnector and SCIMConnector."""

import json
from unittest.mock import MagicMock, patch
import uuid

import pytest
from django.test import override_settings

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.systems.models import System, SystemAccess, SystemGroup, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory
from apps.systems.services.connectors.manifest import ConnectorManifest, SSRFValidationError


@pytest.mark.django_db
class TestManifestAndSSRFGuard:
    """Validate ConnectorManifest schema and SSRF prevention rules."""

    @override_settings(ALLOW_PRIVATE_CONNECTOR_URLS=False)
    def test_rejects_loopback_metadata_and_insecure_http_urls(self) -> None:
        bad_urls = [
            "http://api.vendor.example/v1",
            "https://127.0.0.1/api",
            "https://localhost:8080/api",
            "https://169.254.169.254/latest/meta-data/",
            "https://10.10.1.5/v1",
        ]
        for bad in bad_urls:
            with pytest.raises(SSRFValidationError):
                ConnectorManifest.validate_safe_url(bad)

    @override_settings(ALLOW_PRIVATE_CONNECTOR_URLS=True)
    def test_allows_private_https_or_internal_when_flag_enabled(self) -> None:
        ConnectorManifest.validate_safe_url("https://10.10.1.5/v1")


@pytest.mark.django_db
class TestDeclarativeRESTConnector:
    """Validate declarative sync, pagination, and direct/dry-run provisioning & revocation."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @patch("apps.systems.services.connectors.manifest.ConnectorManifest.resolve_hostname_ips", return_value=["93.184.216.34"])
    @patch("requests.Session.request")
    def test_declarative_rest_sync_pagination_provision_and_revoke(
        self, mock_request: MagicMock, _mock_dns: MagicMock
    ) -> None:
        manifest = {
            "base_url": "https://api.acme-saas.example/v1",
            "auth": {"type": "bearer", "token_field": "api_token"},
            "users_endpoint": {
                "path": "/members",
                "method": "GET",
                "users_path": "data.items",
                "pagination": {
                    "strategy": "cursor",
                    "param_name": "cursor",
                    "next_cursor_path": "data.next_cursor",
                },
            },
            "field_mapping": {
                "id": "member_id",
                "email": "email",
                "name": "profile.full_name",
                "status": "state",
                "role": "role_name",
            },
            "provision_endpoint": {
                "method": "POST",
                "path_template": "/members",
                "json_body_template": {"email": "{external_id}", "role": "{role_or_group}"},
            },
            "revoke_endpoint": {
                "method": "DELETE",
                "path_template": "/members/{external_id}",
            },
        }
        system = System.objects.create(
            name="Acme SaaS",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CUSTOM_REST,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"api_token": "sec-tok-123"}),
            config={"manifest": manifest},
            organization_id=self.org_id,
        )

        page_1 = MagicMock(status_code=200)
        page_1.json.return_value = {
            "data": {
                "items": [
                    {
                        "member_id": "m-1",
                        "email": "dana@corp.example",
                        "profile": {"full_name": "Dana Sec"},
                        "state": "active",
                        "role_name": "Admin",
                    }
                ],
                "next_cursor": "cur-2",
            }
        }
        page_2 = MagicMock(status_code=200)
        page_2.json.return_value = {
            "data": {
                "items": [
                    {
                        "member_id": "m-2",
                        "email": "evan@corp.example",
                        "profile": {"full_name": "Evan Dev"},
                        "state": "active",
                        "role_name": "Viewer",
                    }
                ],
                "next_cursor": None,
            }
        }
        prov_resp = MagicMock(status_code=201)
        prov_resp.json.return_value = {"id": "m-3"}
        rev_resp = MagicMock(status_code=204, text="")

        mock_request.side_effect = [page_1, page_2, prov_resp, rev_resp]

        connector = ConnectorFactory.get_connector(system)
        stats = connector.sync()
        assert stats["users_synced"] == 2
        assert SystemUser.objects.filter(system=system).count() == 2
        assert SystemAccess.objects.filter(user__system=system, access_level="Admin").exists()

        # Dry-run should NOT make network calls
        dry_res = connector.provision_access("frank@corp.example", "Editor", dry_run=True)
        assert dry_res["status"] == "dry_run"
        assert mock_request.call_count == 2

        # Live provision & revoke
        live_prov = connector.provision_access("frank@corp.example", "Editor")
        assert live_prov["status"] == "success"
        live_rev = connector.revoke_access("m-1", "Admin")
        assert live_rev["status"] == "success"
        assert mock_request.call_count == 4


@pytest.mark.django_db
class TestSCIMConnector:
    """Validate RFC 7644 SCIM 2.0 user/group sync, provisioning, and revocation."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @patch("apps.systems.services.connectors.manifest.ConnectorManifest.resolve_hostname_ips", return_value=["93.184.216.34"])
    @patch("requests.Session.request")
    def test_scim_sync_provision_and_deactivate(
        self, mock_request: MagicMock, _mock_dns: MagicMock
    ) -> None:
        system = System.objects.create(
            name="Okta SCIM App",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.SCIM,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"bearer_token": "scim-token-xyz"}),
            config={"base_url": "https://scim.vendor.example/scim/v2"},
            organization_id=self.org_id,
        )

        users_resp = MagicMock(status_code=200)
        users_resp.json.return_value = {
            "totalResults": 1,
            "itemsPerPage": 100,
            "startIndex": 1,
            "Resources": [
                {
                    "id": "scim-u-1",
                    "userName": "grace@corp.example",
                    "name": {"formatted": "Grace Hopper"},
                    "active": True,
                    "emails": [{"value": "grace@corp.example", "primary": True}],
                }
            ],
        }
        groups_resp = MagicMock(status_code=200)
        groups_resp.json.return_value = {
            "totalResults": 1,
            "Resources": [
                {
                    "id": "scim-g-1",
                    "displayName": "Security-Admins",
                    "members": [{"value": "scim-u-1"}],
                }
            ],
        }
        patch_deactivate = MagicMock(status_code=200)
        patch_deactivate.json.return_value = {"id": "scim-u-1", "active": False}

        mock_request.side_effect = [users_resp, groups_resp, patch_deactivate]

        connector = ConnectorFactory.get_connector(system)
        stats = connector.sync()
        assert stats["users_synced"] == 1
        assert stats["groups_synced"] == 1
        assert SystemGroup.objects.filter(system=system, name="Security-Admins").exists()

        rev = connector.revoke_access("scim-u-1", "__ACCOUNT__")
        assert rev["status"] == "success"
