"""Unit tests for Heymarket, Chili Piper, and Claude.ai (Anthropic Admin) connectors."""

import json
from unittest.mock import MagicMock

import jwt
import pytest

from apps.systems.models import System, SystemAccess, SystemAccount, SystemGroup, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory
from apps.core.models import Organization


@pytest.fixture
def tenant_org(db):
    return Organization.objects.create(name="Acme RevOps Org")


@pytest.mark.django_db
class TestHeymarketConnector:
    """Tests for Heymarket shared inbox & team creator governance connector."""

    def test_jwt_minting_and_sync_inboxes_and_users(self, mocker, tenant_org):
        system = System.objects.create(
            name="Heymarket SMS",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.HEYMARKET,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"secret_id": "hm_sec_123", "secret_key": "super_secret_hm_key_at_least_32_bytes"}),
            config={"default_inbox_ids": [42]},
            organization_id=tenant_org.id,
        )

        captured_headers = {}

        def fake_request(self_sess, method, url, **kwargs):
            captured_headers.update(self_sess.headers)
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if url.endswith("/inboxes"):
                resp.json.return_value = [
                    {
                        "id": 42,
                        "name": "Enterprise Sales SMS",
                        "phone_number": "+14155550100",
                        "users": [{"id": 7, "email": "rep@corp.example", "name": "Casey Rep", "role": "creator"}],
                    }
                ]
            elif url.endswith("/users"):
                resp.json.return_value = {
                    "users": [
                        {"id": 7, "email": "rep@corp.example", "name": "Casey Rep", "role": "creator", "active": True},
                        {"id": 8, "email": "admin@corp.example", "name": "Dana Admin", "role": "admin", "active": True},
                    ]
                }
            return resp

        mocker.patch("requests.Session.request", new=fake_request)

        connector = ConnectorFactory.get_connector(system)
        assert connector.test_connection() is True
        stats = connector.sync()

        # Verify signed HS256 Bearer JWT header was minted from secret_id + secret_key
        auth_header = captured_headers.get("Authorization", "")
        assert auth_header.startswith("Bearer ")
        decoded = jwt.decode(
            auth_header.removeprefix("Bearer "),
            "super_secret_hm_key_at_least_32_bytes",
            algorithms=["HS256"],
        )
        assert decoded["iss"] == "hm_sec_123"

        assert stats["users_synced"] == 2
        assert stats["groups_synced"] == 1
        assert SystemGroup.all_objects.filter(system=system, group_id="inbox:42").exists()
        assert SystemAccess.all_objects.filter(
            user__system=system,
            user__email="rep@corp.example",
            resource_type="heymarket_inbox",
            resource_id="42",
        ).exists()

    def test_provision_and_revoke_heymarket_user(self, mocker, tenant_org):
        system = System.objects.create(
            name="Heymarket Prod",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.HEYMARKET,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_token": "hm_static_jwt"}),
            organization_id=tenant_org.id,
        )
        calls = []

        def fake_request(self_sess, method, url, **kwargs):
            calls.append((method, url, kwargs.get("json")))
            resp = MagicMock()
            resp.status_code = 201 if method == "POST" else 204
            resp.json.return_value = {"id": 99, "email": "newhire@corp.example"}
            return resp

        mocker.patch("requests.Session.request", new=fake_request)
        connector = ConnectorFactory.get_connector(system)

        prov = connector.provision_access("newhire@corp.example", "inbox:42", dry_run=False)
        assert prov["status"] == "success"
        assert any(m == "POST" and "/inboxes/42/users" in u for m, u, _ in calls)

        SystemUser.all_objects.create(
            system=system,
            user_id="99",
            name="New Hire",
            email="newhire@corp.example",
            status="active",
            organization_id=tenant_org.id,
        )
        rev = connector.revoke_access("newhire@corp.example", "__ACCOUNT__", dry_run=False)
        assert rev["status"] == "success"
        assert any(m == "DELETE" and u.endswith("/users/99") for m, u, _ in calls)


@pytest.mark.django_db
class TestChiliPiperConnector:
    """Tests for Chili Piper Edge API Workspaces, Teams & User provisioning/offboarding."""

    def test_sync_workspaces_teams_and_users_and_jml(self, mocker, tenant_org):
        system = System.objects.create(
            name="Chili Piper Fire",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CHILIPIPER,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"api_token": "cp_edge_tok_123"}),
            config={"default_workspace_id": "ws_na"},
            organization_id=tenant_org.id,
        )
        calls = []

        def fake_request(self_sess, method, url, **kwargs):
            calls.append((method, url, kwargs.get("json")))
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if method == "GET" and url.endswith("/workspaces"):
                resp.json.return_value = [{"id": "ws_na", "name": "North America Inbound"}]
            elif method == "GET" and url.endswith("/users"):
                resp.json.return_value = [
                    {
                        "id": "cp_u1",
                        "email": "ae1@corp.example",
                        "name": "Alex AE",
                        "status": "ACTIVE",
                        "role": "BOOKER",
                        "workspaceIds": ["ws_na"],
                    }
                ]
            elif method == "GET" and "/teams" in url:
                resp.json.return_value = [
                    {
                        "id": "team_ent",
                        "name": "Enterprise Round Robin",
                        "workspaceId": "ws_na",
                        "members": [{"userId": "cp_u1", "weight": 100}],
                    }
                ]
            else:
                resp.status_code = 200
                resp.json.return_value = {"id": "cp_u2", "status": "ok"}
            return resp

        mocker.patch("requests.Session.request", new=fake_request)
        connector = ConnectorFactory.get_connector(system)
        stats = connector.sync()

        assert stats["users_synced"] == 1
        assert stats["groups_synced"] == 1
        assert SystemAccount.all_objects.filter(system=system, account_id="ws_na").exists()
        assert SystemAccess.all_objects.filter(
            user__system=system, resource_type="chilipiper_team", resource_id="team_ent"
        ).exists()

        # Provision via user-copy clone:<email>
        clone_res = connector.provision_access("new.ae@corp.example", "clone:ae1@corp.example", dry_run=False)
        assert clone_res["status"] == "success"
        assert any(m == "POST" and "/users/copy" in u for m, u, _ in calls)

        # Offboard rep cleanly
        rev_res = connector.revoke_access("ae1@corp.example", "__ACCOUNT__", dry_run=False)
        assert rev_res["status"] == "success"
        assert any(m == "DELETE" and u.endswith("/users/cp_u1") for m, u, _ in calls)


@pytest.mark.django_db
class TestClaudeAdminConnector:
    """Tests for Claude.ai / Anthropic Admin API (Users, Invites & Workspaces)."""

    def test_sync_users_pending_invites_and_workspaces(self, mocker, tenant_org):
        system = System.objects.create(
            name="Claude.ai Enterprise",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CLAUDE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"admin_api_key": "sk-ant-admin01-testkey"}),
            organization_id=tenant_org.id,
        )
        calls = []

        def fake_request(self_sess, method, url, **kwargs):
            calls.append((method, url, kwargs.get("json"), dict(self_sess.headers)))
            resp = MagicMock()
            resp.status_code = 200
            resp.raise_for_status = MagicMock()
            if method == "GET" and url.endswith("/users"):
                resp.json.return_value = {
                    "data": [
                        {"id": "usr_01", "email": "eng@corp.example", "name": "Sam Eng", "role": "claude_code_user"},
                        {"id": "usr_02", "email": "sec@corp.example", "name": "Pat CISO", "role": "admin"},
                    ],
                    "has_more": False,
                }
            elif method == "GET" and url.endswith("/invites"):
                resp.json.return_value = {
                    "data": [
                        {"id": "inv_99", "email": "contractor@ext.example", "role": "developer", "status": "pending"}
                    ],
                    "has_more": False,
                }
            elif method == "GET" and url.endswith("/workspaces"):
                resp.json.return_value = {
                    "data": [{"id": "wrkspc_prod", "name": "Prod Agents", "archived_at": None}],
                    "has_more": False,
                }
            elif method == "GET" and url.endswith("/workspaces/wrkspc_prod/members"):
                resp.json.return_value = {
                    "data": [{"user_id": "usr_01", "workspace_role": "workspace_developer"}],
                    "has_more": False,
                }
            else:
                resp.status_code = 200
                resp.json.return_value = {"id": "inv_100", "type": "user_deleted"}
            return resp

        mocker.patch("requests.Session.request", new=fake_request)
        connector = ConnectorFactory.get_connector(system)
        assert connector.test_connection() is True
        stats = connector.sync()

        # Check required Anthropic headers
        _, _, _, hdrs = calls[0]
        assert hdrs["x-api-key"] == "sk-ant-admin01-testkey"
        assert hdrs["anthropic-version"] == "2023-06-01"

        assert stats["users_synced"] == 3  # 2 active users + 1 pending invite
        assert stats["groups_synced"] == 1
        assert SystemAccess.all_objects.filter(
            user__email="eng@corp.example",
            resource_type="claude_workspace",
            resource_id="wrkspc_prod",
            access_level="workspace_developer",
        ).exists()
        invited_user = SystemUser.all_objects.get(system=system, email="contractor@ext.example")
        assert invited_user.status == "invited"

        # Provision Claude Code seat via /invites
        prov = connector.provision_access("newdev@corp.example", "claude_code_user", dry_run=False)
        assert prov["status"] == "success"
        assert any(
            m == "POST" and u.endswith("/invites") and body == {"email": "newdev@corp.example", "role": "claude_code_user"}
            for m, u, body, _ in calls
        )

        # Provision existing user into workspace
        ws_prov = connector.provision_access(
            "eng@corp.example", "workspace:wrkspc_prod:workspace_admin", dry_run=False
        )
        assert ws_prov["status"] == "success"
        assert any(
            m == "POST" and u.endswith("/workspaces/wrkspc_prod/members")
            for m, u, _, _ in calls
        )

        # Revoke pending invite withdraws invite via DELETE /invites/{id}
        inv_rev = connector.revoke_access("contractor@ext.example", "__ACCOUNT__", dry_run=False)
        assert inv_rev["status"] == "success"
        assert any(m == "DELETE" and u.endswith("/invites/inv_99") for m, u, _, _ in calls)

        # Revoke active user deletes org user via DELETE /users/{id}
        usr_rev = connector.revoke_access("eng@corp.example", "__ACCOUNT__", dry_run=False)
        assert usr_rev["status"] == "success"
        assert any(m == "DELETE" and u.endswith("/users/usr_01") for m, u, _, _ in calls)
