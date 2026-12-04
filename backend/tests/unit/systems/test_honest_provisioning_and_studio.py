"""TDD tests for Workstream B: Honest Provisioning/Deprovisioning & Connector Studio upgrades."""

from datetime import timedelta
import json
from unittest.mock import MagicMock, patch
import uuid

from django.utils import timezone
import pytest

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import (
    Campaign,
    LifecycleAction,
    Recommendation,
    TemporalAccessGrant,
)
from apps.reviews.services.lifecycle.jml_service import JMLAutomationService
from apps.reviews.services.remediation.orchestrator import RemediationOrchestrator
from apps.reviews.tasks import auto_expire_access_grants
from apps.systems.models import System, SystemUser
from apps.systems.services.connector_factory import ConnectorFactory
from apps.systems.services.connector_generator import ConnectorGeneratorService
from apps.systems.services.connectors.declarative_rest import DeclarativeRESTConnector
from apps.systems.services.slack_bot_service import SlackBotService
from apps.users.models import User


@pytest.mark.django_db
class TestHonestProvisioningAndDirectConnectors:
    """Verify connectors never fake success and execute real API calls or ITSM escalation."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)

    def teardown_method(self) -> None:
        clear_current_organization_id()

    def test_unimplemented_connector_returns_manual_required_instead_of_fake_success(self) -> None:
        gong = System.objects.create(
            name="Gong Revenue",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GONG,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_key": "k", "access_key_secret": "s"}),
            config={"provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )
        connector = ConnectorFactory.get_connector(gong)
        prov = connector.provision_access("rep@corp.example", "Recorder")
        rev = connector.revoke_access("rep@corp.example", "Recorder")
        assert prov["status"] == "manual_required"
        assert rev["status"] == "manual_required"

    @patch("boto3.client")
    def test_aws_direct_provisioning_attaches_policy_or_group(self, mock_boto: MagicMock) -> None:
        iam_mock = MagicMock()
        mock_boto.return_value = iam_mock
        aws = System.objects.create(
            name="AWS Core",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.AWS,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_key": "AKIA_TEST", "secret_key": "SECRET_TEST"}),
            config={"provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )
        connector = ConnectorFactory.get_connector(aws)

        res_group = connector.provision_access("alice", "SecOpsGroup")
        assert res_group["status"] == "success"
        iam_mock.add_user_to_group.assert_called_once_with(
            GroupName="SecOpsGroup", UserName="alice"
        )

        res_pol = connector.provision_access(
            "arn:aws:iam::123456789012:user/bob",
            "arn:aws:iam::aws:policy/PowerUserAccess",
        )
        assert res_pol["status"] == "success"
        iam_mock.attach_user_policy.assert_called_once_with(
            UserName="bob", PolicyArn="arn:aws:iam::aws:policy/PowerUserAccess"
        )

    @patch("google.oauth2.service_account.Credentials.from_service_account_info")
    @patch("googleapiclient.discovery.build")
    def test_gcp_direct_provisioning_and_revocation_updates_iam_bindings(
        self, mock_build: MagicMock, mock_creds: MagicMock
    ) -> None:
        mock_creds.return_value = MagicMock()
        crm = MagicMock()
        projects = crm.projects.return_value
        projects.getIamPolicy.return_value.execute.return_value = {
            "bindings": [{"role": "roles/viewer", "members": ["user:bob@corp.example"]}],
            "etag": "etag-1",
        }
        projects.setIamPolicy.return_value.execute.return_value = {"etag": "etag-2"}
        mock_build.return_value = crm

        gcp = System.objects.create(
            name="GCP Prod",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GCP,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"project_id": "ohlad-prod", "client_email": "sa@gcp"}),
            config={"provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )
        connector = ConnectorFactory.get_connector(gcp)

        prov = connector.provision_access("alice@corp.example", "roles/editor")
        assert prov["status"] == "success"
        set_call_body = projects.setIamPolicy.call_args[1]["body"]["policy"]
        assert any(
            b["role"] == "roles/editor" and "user:alice@corp.example" in b["members"]
            for b in set_call_body["bindings"]
        )

        rev = connector.revoke_access("bob@corp.example", "__ACCOUNT__")
        assert rev["status"] == "success"
        rev_body = projects.setIamPolicy.call_args[1]["body"]["policy"]
        assert all("user:bob@corp.example" not in b["members"] for b in rev_body["bindings"])

    @patch("requests.delete")
    @patch("requests.post")
    @patch("requests.patch")
    @patch("requests.get")
    def test_salesforce_direct_provisioning_revocation_and_soql_pagination(
        self,
        mock_get: MagicMock,
        mock_patch: MagicMock,
        mock_post: MagicMock,
        mock_delete: MagicMock,
    ) -> None:
        sf = System.objects.create(
            name="Salesforce CRM",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.SALESFORCE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps(
                {"access_token": "sf_tok_1", "instance_url": "https://corp.my.salesforce.com"}
            ),
            config={"provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )
        connector = ConnectorFactory.get_connector(sf)

        # 1. Account deactivation (__ACCOUNT__)
        mock_get.return_value = MagicMock(
            status_code=200,
            json=lambda: {"records": [{"Id": "005ABC000001"}]},
        )
        mock_patch.return_value = MagicMock(status_code=204)
        rev_acc = connector.revoke_access("ae@corp.example", "__ACCOUNT__")
        assert rev_acc["status"] == "success"
        assert mock_patch.called

        # 2. PermissionSet provisioning & revocation
        mock_get.side_effect = [
            MagicMock(status_code=200, json=lambda: {"records": [{"Id": "005ABC000001"}]}),
            MagicMock(status_code=200, json=lambda: {"records": [{"Id": "0PSXYZ000009"}]}),
        ]
        mock_post.return_value = MagicMock(status_code=201, json=lambda: {"id": "0Pa111"})
        prov_ps = connector.provision_access("ae@corp.example", "SalesOpsPermSet")
        assert prov_ps["status"] == "success"
        assert mock_post.called

        mock_get.side_effect = [
            MagicMock(status_code=200, json=lambda: {"records": [{"Id": "005ABC000001"}]}),
            MagicMock(status_code=200, json=lambda: {"records": [{"Id": "0Pa111"}]}),
        ]
        mock_delete.return_value = MagicMock(status_code=204)
        rev_ps = connector.revoke_access("ae@corp.example", "SalesOpsPermSet")
        assert rev_ps["status"] == "success"
        assert mock_delete.called

    def test_slack_direct_channel_kick_and_invite(self) -> None:
        slack = System.objects.create(
            name="Slack Corp",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.SLACK,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_token": "xoxb-fake-test"}),
            config={"provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )
        connector = ConnectorFactory.get_connector(slack)
        connector.client = MagicMock()
        connector.client.users_lookupByEmail.return_value = {"user": {"id": "U_BOB"}}
        connector.client.conversations_list.return_value = {
            "channels": [{"id": "C_SEC", "name": "sec-ops"}]
        }

        prov = connector.provision_access("bob@corp.example", "sec-ops")
        assert prov["status"] == "success"
        connector.client.conversations_invite.assert_called_once_with(
            channel="C_SEC", users="U_BOB"
        )

        rev = connector.revoke_access("bob@corp.example", "sec-ops")
        assert rev["status"] == "success"
        connector.client.conversations_kick.assert_called_once_with(
            channel="C_SEC", user="U_BOB"
        )

    def test_idp_mapped_revoke_resolves_downstream_user_id_to_email(self) -> None:
        idp = System.objects.create(
            name="Google Workspace IdP",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"client_email": "sa@gws"}),
            organization_id=self.org_id,
        )
        gh = System.objects.create(
            name="GitHub Enterprise",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"token": "ghp_1"}),
            config={
                "provisioning_strategy": "IDP_MAPPED",
                "mapped_idp_system_id": str(idp.id),
                "mapped_idp_group_name": "eng@corp.example",
            },
            organization_id=self.org_id,
        )
        SystemUser.objects.create(
            system=gh,
            user_id="octo-handle-42",
            name="Alice Octo",
            email="alice@corp.example",
            status="active",
            organization_id=self.org_id,
        )
        gh_connector = ConnectorFactory.get_connector(gh)
        idp_mock = MagicMock()
        idp_mock.revoke_access.return_value = {"status": "success"}
        with patch.object(ConnectorFactory, "get_connector", return_value=idp_mock):
            res = gh_connector.revoke_access("octo-handle-42", "__ACCOUNT__")
            assert res["status"] == "success"
            idp_mock.revoke_access.assert_called_once_with(
                "alice@corp.example", "eng@corp.example"
            )


@pytest.mark.django_db
class TestITSMCredentialWiringAndJITFailureStates:
    """Verify ITSM decrypted credentials & honest JIT grant failure/expiration handling."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)
        self.requester = User.objects.create_user(
            email="dev@corp.example",
            password="StrongPassword!123",
            name="Dev User",
            role="EMPLOYEE",
            slack_id="U_DEV",
            organization_id=self.org_id,
        )
        self.company_admin = User.objects.create_user(
            email="admin@corp.example",
            password="StrongPassword!123",
            name="Company Admin",
            role="COMPANY_ADMIN",
            slack_id="U_CADMIN",
            organization_id=self.org_id,
        )
        self.jira = System.objects.create(
            name="Jira ITSM",
            type="TICKETING",
            connector_type="JIRA",
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps(
                {"user_email": "jira-bot@corp.example", "api_token": "secret-jira-tok"}
            ),
            config={"base_url": "https://corp.atlassian.net", "project_key": "ITSM"},
            organization_id=self.org_id,
        )
        self.gong = System.objects.create(
            name="Gong Manual App",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GONG,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_key": "k", "access_key_secret": "s"}),
            config={"provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )

    def teardown_method(self) -> None:
        clear_current_organization_id()

    @patch("requests.post")
    def test_jml_and_remediation_orchestrator_merge_decrypted_itsm_credentials(
        self, mock_post: MagicMock
    ) -> None:
        mock_post.return_value = MagicMock(
            status_code=201, json=lambda: {"key": "ITSM-888"}
        )

        # 1. JML manual_required escalation uses tenant Jira System credentials!
        act = LifecycleAction.objects.create(
            user=self.requester,
            system=self.gong,
            action_type=LifecycleAction.ActionType.PROVISION,
            trigger=LifecycleAction.Trigger.JOINER,
            external_user_id=self.requester.email,
            access_level="Recorder",
            status=LifecycleAction.Status.APPROVED,
            reason="Birthright onboarding",
            organization_id=self.org_id,
        )
        executed = JMLAutomationService().execute_action(act.id)
        assert executed.status == LifecycleAction.Status.ESCALATED_TO_JIRA
        assert executed.ticket_id == "ITSM-888"
        assert mock_post.call_args[1]["auth"] == ("jira-bot@corp.example", "secret-jira-tok")

        # 2. RemediationOrchestrator also merges decrypted Jira credentials
        camp = Campaign.objects.create(
            name="Q4 Audit", total_users=0, status="ACTIVE", organization_id=self.org_id
        )
        rec = Recommendation.objects.create(
            campaign=camp,
            user=self.requester,
            access_level="Admin",
            ai_action="REVOKE",
            ai_citation="Unused",
            matching_evidence={"system_name": self.gong.name},
            organization_id=self.org_id,
        )
        RemediationOrchestrator().escalate_failure(rec, "API 500")
        rec.refresh_from_db()
        assert rec.remediation_ticket_id == "ITSM-888"

    @patch("apps.systems.services.slack_service.SlackService.send_message")
    def test_jit_approval_allows_company_admin_and_refuses_active_on_failed_provision(
        self, _mock_slack: MagicMock
    ) -> None:
        grant = TemporalAccessGrant.objects.create(
            user=self.requester,
            system=self.gong,  # Gong returns status="manual_required"
            access_level="Admin",
            justification="Customer call debug",
            expires_at=timezone.now() + timedelta(hours=1),
            status=TemporalAccessGrant.Status.PENDING_APPROVAL,
            organization_id=self.org_id,
        )
        with patch("requests.post") as mock_jira_post:
            mock_jira_post.return_value = MagicMock(
                status_code=201, json=lambda: {"key": "ITSM-901"}
            )
            res = SlackBotService().approve_jit_grant(grant.id, self.company_admin.slack_id)

        grant.refresh_from_db()
        # Must NOT claim ACTIVE when automated provisioning did not succeed!
        assert res["status"] in ("manual_required", "provision_failed")
        assert grant.status != TemporalAccessGrant.Status.ACTIVE

    @patch("apps.systems.services.slack_service.SlackService.send_message")
    def test_auto_expire_keeps_grant_active_for_retry_when_revocation_fails(
        self, _mock_slack: MagicMock
    ) -> None:
        grant = TemporalAccessGrant.objects.create(
            user=self.requester,
            system=self.gong,  # Gong revoke returns status="manual_required"
            access_level="Admin",
            justification="Temp debug",
            granted_at=timezone.now() - timedelta(hours=2),
            expires_at=timezone.now() - timedelta(minutes=10),
            status=TemporalAccessGrant.Status.ACTIVE,
            organization_id=self.org_id,
        )
        with patch("requests.post") as mock_jira_post:
            mock_jira_post.return_value = MagicMock(
                status_code=201, json=lambda: {"key": "ITSM-902"}
            )
            expired_count = auto_expire_access_grants()

        grant.refresh_from_db()
        assert expired_count == 0
        assert grant.status == TemporalAccessGrant.Status.ACTIVE
        assert grant.remediation_verified is False


@pytest.mark.django_db
class TestConnectorStudioUpgrades:
    """Verify OpenAPI auth/pagination extraction, OAuth2 caching, URL-safe templates, and 429 retry."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)

    def teardown_method(self) -> None:
        clear_current_organization_id()

    def test_openapi_extracts_custom_api_key_header_oauth2_url_limit_param_and_nested_delete(
        self,
    ) -> None:
        spec = {
            "openapi": "3.0.3",
            "servers": [{"url": "https://api.acme-saas.example"}],
            "components": {
                "securitySchemes": {
                    "CustomKey": {"type": "apiKey", "in": "header", "name": "X-Acme-Token"}
                }
            },
            "paths": {
                "/v1/users": {
                    "get": {
                        "parameters": [
                            {"name": "page", "in": "query"},
                            {"name": "per_page", "in": "query"},
                        ],
                        "responses": {
                            "200": {
                                "content": {
                                    "application/json": {
                                        "example": {
                                            "data": [
                                                {
                                                    "id": "u-1",
                                                    "email": "a@corp.example",
                                                    "name": "Alice",
                                                    "role": "admin",
                                                }
                                            ]
                                        }
                                    }
                                }
                            }
                        },
                    }
                },
                "/v1/users/{user_id}/roles/{role_id}": {"delete": {"responses": {"204": {}}}},
            },
        }
        gen = ConnectorGeneratorService().generate_manifest(
            system_name="Acme SaaS", openapi_spec=spec
        )
        manifest = gen["manifest"]
        assert manifest["auth"]["type"] == "api_key_header"
        assert manifest["auth"]["header_name"] == "X-Acme-Token"
        assert manifest["users_endpoint"]["pagination"]["limit_param"] == "per_page"
        assert (
            manifest["revoke_endpoint"]["path_template"]
            == "/v1/users/{user_id}/roles/{role_or_group}"
        )

        # Also check OAuth2 tokenUrl + scope extraction
        oauth_spec = {
            "openapi": "3.0.3",
            "servers": [{"url": "https://api.oauth-saas.example"}],
            "components": {
                "securitySchemes": {
                    "OAuth": {
                        "type": "oauth2",
                        "flows": {
                            "clientCredentials": {
                                "tokenUrl": "https://auth.oauth-saas.example/oauth/token",
                                "scopes": {"users:read": "Read users", "users:write": "Write"},
                            }
                        },
                    }
                }
            },
            "paths": {"/users": {"get": {}}},
        }
        oauth_gen = ConnectorGeneratorService().generate_manifest(
            system_name="OAuth SaaS", openapi_spec=oauth_spec
        )
        assert oauth_gen["manifest"]["auth"]["type"] == "oauth2_client_credentials"
        assert (
            oauth_gen["manifest"]["auth"]["token_url"]
            == "https://auth.oauth-saas.example/oauth/token"
        )
        assert "users:read" in (oauth_gen["manifest"]["auth"]["scope"] or "")

    @patch("apps.systems.services.connectors.manifest.ConnectorManifest.resolve_hostname_ips")
    @patch("time.sleep")
    def test_declarative_connector_caches_oauth_quotes_templates_and_retries_429(
        self, mock_sleep: MagicMock, mock_dns: MagicMock
    ) -> None:
        mock_dns.return_value = ["93.184.216.34"]
        sys_obj = System.objects.create(
            name="Custom Vendor",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CUSTOM_REST,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"client_id": "cid", "client_secret": "csec"}),
            config={
                "manifest": {
                    "base_url": "https://api.vendor.example",
                    "auth": {
                        "type": "oauth2_client_credentials",
                        "token_url": "https://api.vendor.example/oauth/token",
                    },
                    "users_endpoint": {"path": "/v1/users"},
                    "revoke_endpoint": {
                        "method": "DELETE",
                        "path_template": "/v1/users/{user_id}/roles/{role_or_group}",
                    },
                }
            },
            organization_id=self.org_id,
        )
        SystemUser.objects.create(
            system=sys_obj,
            user_id="usr/99",
            name="Alice",
            email="alice+tag@corp.example",
            status="active",
            organization_id=self.org_id,
        )
        connector = DeclarativeRESTConnector(sys_obj)

        tok_resp = MagicMock(
            status_code=200,
            headers={},
            json=lambda: {"access_token": "cached_tok_123", "expires_in": 3600},
        )
        rate_limited = MagicMock(status_code=429, headers={"Retry-After": "1"}, text="Too Many")
        del_ok = MagicMock(status_code=204, headers={}, text="")

        with patch.object(
            connector.session,
            "request",
            side_effect=[tok_resp, rate_limited, del_ok, del_ok],
        ) as mock_req:
            r1 = connector.revoke_access("alice+tag@corp.example", "Admin /Billing")
            r2 = connector.revoke_access("alice+tag@corp.example", "Viewer")
            assert r1["status"] == "success"
            assert r2["status"] == "success"
            assert mock_sleep.called
            # Token endpoint should only be called ONCE across both revoke_access calls!
            token_calls = [
                c for c in mock_req.call_args_list if "/oauth/token" in str(c.args[1])
            ]
            assert len(token_calls) == 1
            # Verify URL-encoding ofusr/99 and Admin /Billing in DELETE URL
            delete_urls = [
                str(c.args[1]) for c in mock_req.call_args_list if c.args[0] == "DELETE"
            ]
            assert "usr%2F99" in delete_urls[0]
            assert "Admin%20%2FBilling" in delete_urls[0]
