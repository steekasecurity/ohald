"""Unit and API tests for Atlassian Admin Orgs, Gong SCIM/REST, and Custom Google Workspace Aliases."""

import json
from unittest.mock import MagicMock, patch

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.core.context import set_current_organization_id
from apps.core.models import Organization
from apps.systems.models import System, SystemAccess, SystemAccount, SystemGroup, SystemUser
from apps.systems.services.connectors.atlassian import AtlassianConnector
from apps.systems.services.connectors.gong import GongConnector
from apps.systems.services.connectors.google_workspace import GoogleWorkspaceConnector
from apps.users.models import User


def _resp(payload, status_code: int = 200):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    resp.raise_for_status = MagicMock()
    return resp


@pytest.fixture
def tenant_org(db):
    org = Organization.objects.create(name="Acme Governance Org")
    set_current_organization_id(org.id)
    return org


@pytest.fixture
def admin_user(tenant_org):
    return User.objects.create_user(
        email="admin@acme.example",
        password="StrongAdminPass!2026#X",
        name="Acme Admin",
        organization_id=tenant_org.id,
        role=User.Role.COMPANY_ADMIN,
    )


class TestAtlassianAdminOrgConnector:
    """Verify Atlassian Admin Organization (`org_id`) sync, org suspension/restoration, and groups."""

    def test_org_sync_users_products_and_directory_groups(self, tenant_org):
        system = System.objects.create(
            name="Atlassian Admin Org",
            organization_id=tenant_org.id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.ATLASSIAN,
            credentials=json.dumps({"admin_api_key": "atl-admin-token"}),
            config={"org_id": "org-123"},
            status=System.SystemStatus.ACTIVE,
        )

        def fake_http(method, url, **kwargs):
            if method == "GET" and url.endswith("/admin/v1/orgs/org-123/users"):
                return _resp(
                    {
                        "data": [
                            {
                                "account_id": "atl-u1",
                                "name": "Alice Eng",
                                "email": "alice@acme.example",
                                "account_status": "active",
                                "account_type": "atlassian",
                                "product_access": [
                                    {"key": "jira-software", "name": "Jira Software"},
                                    {"key": "confluence", "name": "Confluence"},
                                ],
                            }
                        ],
                        "links": {},
                    }
                )
            if method == "GET" and url.endswith("/admin/v2/orgs/org-123/directories"):
                return _resp({"data": [{"directoryId": "dir-99", "name": "Primary Directory"}]})
            if method == "GET" and url.endswith("/admin/v2/orgs/org-123/directories/dir-99/groups"):
                return _resp({"data": [{"id": "grp-eng", "name": "atlassian-engineering"}], "links": {}})
            if method == "GET" and "/groups/grp-eng/memberships" in url:
                return _resp({"data": [{"account_id": "atl-u1"}], "links": {}})
            raise AssertionError(f"Unexpected Atlassian request: {method} {url}")

        with patch("apps.systems.services.connectors.atlassian.safe_http_request", side_effect=fake_http):
            stats = AtlassianConnector(system).sync()

        assert stats["users_synced"] == 1
        assert stats["groups_synced"] == 1
        user = SystemUser.all_objects.get(system=system, user_id="atl-u1")
        assert user.email == "alice@acme.example"
        assert SystemAccess.all_objects.filter(
            user=user, resource_type="product", resource_id="jira-software"
        ).exists()
        assert SystemAccess.all_objects.filter(
            user=user, resource_type="group", resource_id="grp-eng"
        ).exists()

    def test_org_provision_and_revoke_suspend_and_group_membership(self, tenant_org):
        system = System.objects.create(
            name="Atlassian Admin Org",
            organization_id=tenant_org.id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.ATLASSIAN,
            credentials=json.dumps({"admin_api_key": "atl-admin-token"}),
            config={"org_id": "org-123", "provisioning_strategy": "direct"},
            status=System.SystemStatus.ACTIVE,
        )
        SystemUser.objects.create(
            system=system,
            organization_id=tenant_org.id,
            user_id="atl-u1",
            email="alice@acme.example",
            name="Alice Eng",
            status="active",
        )
        calls = []

        def fake_http(method, url, **kwargs):
            calls.append((method, url, kwargs.get("json")))
            return _resp({"message": "ok"}, status_code=200)

        connector = AtlassianConnector(system)
        with patch("apps.systems.services.connectors.atlassian.safe_http_request", side_effect=fake_http):
            prov_grp = connector._execute_direct_provisioning("alice@acme.example", "group:grp-eng")
            rev_grp = connector._execute_direct_revocation("alice@acme.example", "group:grp-eng")
            rev_acc = connector._execute_direct_revocation("alice@acme.example", "__ACCOUNT__")
            prov_acc = connector._execute_direct_provisioning("alice@acme.example", "__ACCOUNT__")

        assert prov_grp["status"] == "success"
        assert rev_grp["status"] == "success"
        assert rev_acc["status"] == "success"
        assert prov_acc["status"] == "success"
        assert any(
            m == "POST" and u.endswith("/admin/v1/orgs/org-123/directory/groups/grp-eng/memberships")
            for m, u, _ in calls
        )
        assert any(
            m == "DELETE"
            and u.endswith("/admin/v1/orgs/org-123/directory/groups/grp-eng/memberships/atl-u1")
            for m, u, _ in calls
        )
        assert any(
            m == "POST" and u.endswith("/admin/v1/orgs/org-123/directory/users/atl-u1/suspend-access")
            for m, u, _ in calls
        )
        assert any(
            m == "POST" and u.endswith("/admin/v1/orgs/org-123/directory/users/atl-u1/restore-access")
            for m, u, _ in calls
        )


class TestGongConnectorGovernance:
    """Verify Gong cursor sync, Workspaces/Permission Profiles, SCIM v2 writes, and read-only fallback."""

    def test_gong_workspaces_profiles_sync_and_scim_lifecycle(self, tenant_org):
        system = System.objects.create(
            name="Gong Revenue Intelligence",
            organization_id=tenant_org.id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GONG,
            credentials=json.dumps(
                {
                    "access_key": "gong-key",
                    "access_key_secret": "gong-secret",
                    "scim_bearer_token": "gong-scim-tok",
                }
            ),
            config={"sync_workspaces": True, "provisioning_strategy": "direct"},
            status=System.SystemStatus.ACTIVE,
        )

        def fake_http(method, url, **kwargs):
            if method == "GET" and url.endswith("/v2/users"):
                return _resp(
                    {
                        "users": [
                            {
                                "id": "g-101",
                                "emailAddress": "rep@acme.example",
                                "firstName": "Riley",
                                "lastName": "Rep",
                                "active": True,
                            }
                        ],
                        "records": {},
                    }
                )
            if method == "GET" and url.endswith("/v2/workspaces"):
                return _resp({"workspaces": [{"id": "ws-1", "name": "North America Sales"}]})
            if method == "GET" and url.endswith("/v2/permission-profile"):
                return _resp({"profiles": [{"id": "prof-ae", "name": "Account Executive"}]})
            if method == "GET" and url.endswith("/v2/permission-profile/users"):
                return _resp({"users": [{"id": "g-101", "emailAddress": "rep@acme.example"}]})
            if method == "GET" and "/scim/v2/Users" in url:
                return _resp({"Resources": [{"id": "scim-101", "userName": "rep@acme.example"}]})
            if method == "POST" and url.endswith("/scim/v2/Users"):
                return _resp({"id": "scim-202", "userName": "newhire@acme.example"}, status_code=201)
            if method == "PATCH" and url.endswith("/scim/v2/Users/scim-101"):
                return _resp({"id": "scim-101", "active": False})
            raise AssertionError(f"Unexpected Gong call: {method} {url}")

        connector = GongConnector(system)
        with patch("apps.systems.services.connectors.gong.safe_http_request", side_effect=fake_http):
            stats = connector.sync()
            prov = connector._execute_direct_provisioning("newhire@acme.example", "Account Executive")
            rev = connector._execute_direct_revocation("rep@acme.example", "__ACCOUNT__")

        assert stats["users_synced"] == 1
        assert SystemAccount.all_objects.filter(system=system, account_id="ws-1").exists()
        assert SystemGroup.all_objects.filter(system=system, group_id="prof-ae").exists()
        assert prov["status"] == "success"
        assert rev["status"] == "success"

    def test_gong_without_scim_token_returns_honest_manual_required(self, tenant_org):
        system = System.objects.create(
            name="Gong ReadOnly Keys",
            organization_id=tenant_org.id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GONG,
            credentials=json.dumps({"access_key": "k", "access_key_secret": "s"}),
            config={"provisioning_strategy": "direct"},
            status=System.SystemStatus.ACTIVE,
        )
        res = GongConnector(system)._execute_direct_revocation("rep@acme.example", "__ACCOUNT__")
        assert res["status"] == "manual_required"


class TestCustomGoogleWorkspaceAliasWorkflow:
    """Verify live Google Workspace custom alias add/list/remove on connector and REST API."""

    def test_connector_and_api_custom_workspace_alias_workflow(self, tenant_org, admin_user):
        gws = System.objects.create(
            name="Corporate Google Workspace",
            organization_id=tenant_org.id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            credentials=json.dumps({"type": "service_account", "client_email": "sa@acme.iam.gserviceaccount.com"}),
            config={"subject_email": "admin@acme.example"},
            status=System.SystemStatus.ACTIVE,
        )
        SystemUser.objects.create(
            system=gws,
            organization_id=tenant_org.id,
            user_id="gws-u1",
            email="alice@acme.example",
            name="Alice Smith",
            status="active",
        )

        mock_service = MagicMock()
        mock_aliases = mock_service.users.return_value.aliases.return_value
        mock_aliases.list.return_value.execute.return_value = {
            "aliases": [{"alias": "a.smith@acme.example", "primaryEmail": "alice@acme.example"}]
        }
        mock_aliases.insert.return_value.execute.return_value = {
            "alias": "press@acme.example",
            "primaryEmail": "alice@acme.example",
        }
        mock_aliases.delete.return_value.execute.return_value = {}

        client = APIClient()
        client.force_authenticate(user=admin_user)

        with patch.object(GoogleWorkspaceConnector, "_get_service", return_value=mock_service):
            # 1. List existing aliases via GET
            list_resp = client.get(
                f"/api/systems/{gws.id}/workspace_aliases/",
                {"user_email": "alice@acme.example"},
            )
            assert list_resp.status_code == 200
            assert "a.smith@acme.example" in list_resp.data["aliases"]

            # 2. Dry-Run Preview adding a custom alias
            dry_resp = client.post(
                f"/api/systems/{gws.id}/workspace_aliases/",
                {
                    "primary_email": "alice@acme.example",
                    "alias_email": "press@acme.example",
                    "dry_run": True,
                },
                format="json",
            )
            assert dry_resp.status_code == 200
            assert dry_resp.data["status"] == "dry_run"
            mock_aliases.insert.assert_not_called()

            # 3. Execute live Custom Alias addition
            add_resp = client.post(
                f"/api/systems/{gws.id}/workspace_aliases/",
                {
                    "primary_email": "alice@acme.example",
                    "alias_email": "press@acme.example",
                    "dry_run": False,
                },
                format="json",
            )
            assert add_resp.status_code == 200
            assert add_resp.data["status"] == "success"
            mock_aliases.insert.assert_called_once_with(
                userKey="alice@acme.example", body={"alias": "press@acme.example"}
            )
            assert SystemAccess.all_objects.filter(
                user__email="alice@acme.example",
                resource_type="alias",
                resource_id="press@acme.example",
            ).exists()
            assert AuditLog.all_objects.filter(
                organization_id=tenant_org.id, event_type="system.gws.alias_added"
            ).exists()

            # 4. Also verify JML / direct connector `alias:<email>` provisioning & removal
            connector = GoogleWorkspaceConnector(gws)
            jml_rev = connector._execute_direct_revocation("alice@acme.example", "alias:press@acme.example")
            assert jml_rev["status"] == "success"
            mock_aliases.delete.assert_called_once_with(
                userKey="alice@acme.example", alias="press@acme.example"
            )
