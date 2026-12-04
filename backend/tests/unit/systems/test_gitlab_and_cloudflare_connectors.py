"""Unit tests for native GitLab and Cloudflare connectors (Sync, Provision, Revoke)."""

import json
import uuid
from unittest.mock import MagicMock

import pytest

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.core.models import Organization
from apps.systems.models import System, SystemAccess, SystemGroup, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory


def _json_resp(payload, status_code: int = 200, headers=None):
    resp = MagicMock()
    resp.status_code = status_code
    resp.headers = headers or {}
    resp.links = {}
    resp.text = json.dumps(payload)
    resp.json.return_value = payload
    resp.raise_for_status = MagicMock()
    if status_code >= 400:
        resp.raise_for_status.side_effect = RuntimeError(f"HTTP {status_code}")
    return resp


@pytest.mark.django_db
class TestGitLabAndCloudflareConnectors:
    """Verify native GITLAB and CLOUDFLARE connectors with zero external network calls."""

    def setup_method(self):
        self.org_id = uuid.uuid4()
        self.org = Organization.objects.create(id=self.org_id, name="DevSecOps Tenant")
        set_current_organization_id(self.org_id)

    def teardown_method(self):
        clear_current_organization_id()

    def test_gitlab_connector_syncs_members_saml_emails_and_subgroups(self, mocker):
        gl = System.objects.create(
            name="GitLab SaaS",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITLAB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"private_token": "glpat-mock-secret"}),
            config={"group_id": "acme-eng", "provisioning_strategy": "direct"},
        )

        def fake_request(_self, method, url, **kwargs):
            if url.endswith("/groups/acme-eng"):
                return _json_resp({"id": 900, "full_path": "acme-eng"})
            if url.endswith("/groups/acme-eng/saml_links") or "/members" in url and "saml" in url:
                return _json_resp([])
            if url.endswith("/groups/acme-eng/members/all"):
                return _json_resp(
                    [
                        {
                            "id": 42,
                            "username": "alice_gl",
                            "name": "Alice Security",
                            "state": "active",
                            "access_level": 40,
                            "group_saml_identity": {"extern_uid": "alice@corp.example"},
                        },
                        {
                            "id": 77,
                            "username": "bob_gl",
                            "name": "Bob Dev",
                            "email": "bob@corp.example",
                            "state": "blocked",
                            "access_level": 30,
                        },
                    ]
                )
            if url.endswith("/groups/acme-eng/subgroups"):
                return _json_resp([{"id": 901, "full_path": "acme-eng/platform", "name": "Platform"}])
            if url.endswith("/groups/901/members"):
                return _json_resp([{"id": 42, "username": "alice_gl", "access_level": 50}])
            return _json_resp([])

        mocker.patch("apps.core.utils.http_safety.SafeHTTPSession.request", new=fake_request)

        connector = ConnectorFactory.get_connector(gl)
        assert connector.test_connection() is True
        stats = connector.sync()
        assert stats["users_synced"] == 2
        assert stats["groups_synced"] == 1

        alice = SystemUser.objects.get(system=gl, user_id="42")
        assert alice.email == "alice@corp.example"
        assert alice.status == "active"
        assert SystemAccess.objects.filter(user=alice, access_level="Maintainer").exists()
        assert SystemGroup.objects.get(system=gl, group_id="901").members.filter(id=alice.id).exists()

        bob = SystemUser.objects.get(system=gl, user_id="77")
        assert bob.status == "inactive"

    def test_gitlab_connector_provisions_via_invitation_and_revokes_member(self, mocker):
        gl = System.objects.create(
            name="GitLab Group",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITLAB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"private_token": "glpat-mock-secret"}),
            config={"group_id": "acme-eng", "provisioning_strategy": "direct"},
        )
        SystemUser.objects.create(
            system=gl,
            organization_id=self.org_id,
            user_id="42",
            name="Alice",
            email="alice@corp.example",
            status="active",
        )

        calls = []

        def fake_request(_self, method, url, **kwargs):
            calls.append((method.upper(), url, kwargs.get("json")))
            return _json_resp({"status": "success"}, status_code=201 if method.upper() == "POST" else 204)

        mocker.patch("apps.core.utils.http_safety.SafeHTTPSession.request", new=fake_request)

        connector = ConnectorFactory.get_connector(gl)
        prov = connector.provision_access("newhire@corp.example", "Maintainer")
        assert prov["status"] == "success"
        assert calls[0][0] == "POST"
        assert calls[0][1].endswith("/groups/acme-eng/invitations")
        assert calls[0][2]["access_level"] == 40
        assert calls[0][2]["email"] == "newhire@corp.example"

        rev = connector.revoke_access("alice@corp.example", "__ACCOUNT__")
        assert rev["status"] == "success"
        assert calls[1][0] == "DELETE"
        assert calls[1][1].endswith("/groups/acme-eng/members/42")

    def test_cloudflare_connector_syncs_members_and_zero_trust_and_executes_write_ops(self, mocker):
        cf = System.objects.create(
            name="Cloudflare Production",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CLOUDFLARE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"api_token": "cf-secret-token"}),
            config={"account_id": "cf_acc_999", "provisioning_strategy": "direct"},
        )

        calls = []

        def fake_request(_self, method, url, **kwargs):
            calls.append((method.upper(), url, kwargs.get("json")))
            if method.upper() == "GET" and url.endswith("/accounts/cf_acc_999"):
                return _json_resp({"success": True, "result": {"id": "cf_acc_999", "name": "Prod"}})
            if method.upper() == "GET" and url.endswith("/accounts/cf_acc_999/members"):
                return _json_resp(
                    {
                        "success": True,
                        "result": [
                            {
                                "id": "mem_101",
                                "status": "accepted",
                                "user": {
                                    "id": "u_1",
                                    "email": "sre@corp.example",
                                    "first_name": "Sam",
                                    "last_name": "SRE",
                                    "two_factor_authentication_enabled": True,
                                },
                                "roles": [{"id": "role_admin_uuid", "name": "Administrator"}],
                            }
                        ],
                    }
                )
            if method.upper() == "GET" and url.endswith("/accounts/cf_acc_999/access/users"):
                return _json_resp(
                    {
                        "success": True,
                        "result": [
                            {
                                "id": "zt_1",
                                "email": "sre@corp.example",
                                "name": "Sam SRE",
                                "access_seat": True,
                                "gateway_seat": True,
                                "seat_uid": "seat_uid_555",
                            }
                        ],
                    }
                )
            if method.upper() == "GET" and url.endswith("/accounts/cf_acc_999/roles"):
                return _json_resp(
                    {
                        "success": True,
                        "result": [
                            {"id": "role_admin_uuid", "name": "Administrator"},
                            {"id": "role_ro_uuid", "name": "Account Read Only"},
                        ],
                    }
                )
            return _json_resp({"success": True, "result": {"id": "mem_new"}}, status_code=200)

        mocker.patch("apps.core.utils.http_safety.SafeHTTPSession.request", new=fake_request)

        connector = ConnectorFactory.get_connector(cf)
        assert connector.test_connection() is True
        stats = connector.sync()
        assert stats["users_synced"] == 1

        su = SystemUser.objects.get(system=cf, email="sre@corp.example")
        assert su.user_id == "mem_101"
        assert su.raw_data.get("seat_uid") == "seat_uid_555"
        assert SystemAccess.objects.filter(user=su, access_level="Administrator").exists()
        assert SystemAccess.objects.filter(user=su, access_level="ZeroTrustSeat").exists()

        # Provision by human role name -> resolves role_ro_uuid automatically
        prov = connector.provision_access("analyst@corp.example", "Account Read Only")
        assert prov["status"] == "success"
        post_calls = [c for c in calls if c[0] == "POST" and c[1].endswith("/accounts/cf_acc_999/members")]
        assert len(post_calls) == 1
        assert post_calls[0][2] == {"email": "analyst@corp.example", "roles": ["role_ro_uuid"], "status": "pending"}

        # Revoke -> deletes account member AND clears Zero Trust seat
        rev = connector.revoke_access("sre@corp.example", "__ACCOUNT__")
        assert rev["status"] == "success"
        del_urls = [c[1] for c in calls if c[0] in ("DELETE", "PATCH") and ("/members/mem_101" in c[1] or "/access/seats" in c[1])]
        assert any("/accounts/cf_acc_999/members/mem_101" in u for u in del_urls)
        assert any("/accounts/cf_acc_999/access/seats" in u for u in del_urls)
