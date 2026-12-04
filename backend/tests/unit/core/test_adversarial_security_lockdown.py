"""Adversarial regression tests verifying P0/P1 security boundary lockdowns."""

import hashlib
import hmac
import json
import logging
import time
import uuid
from unittest.mock import MagicMock, patch

from django.core.signing import BadSignature
from django.test import override_settings
import pytest
from rest_framework.test import APIClient

from apps.core.utils.redaction import scrub_body
from apps.reviews.models import LifecycleAction
from apps.reviews.services.remediation.providers.jira import JiraProvider
from apps.systems.models import ExtractionVerification, System, SystemSyncRequest
from apps.systems.services.connectors.declarative_rest import DeclarativeRESTConnector
from apps.systems.services.connectors.manifest import SSRFValidationError
from apps.systems.services.hris_csv_service import HRISCSVService
from apps.systems.services.oauth_service import OAuthService
from apps.users.models import User
from tests.factories import SystemFactory, UserFactory


@pytest.mark.django_db
class TestAdversarialSecurityLockdown:
    """Tests blocking privilege escalation, secret leaks, cross-tenant bypasses, and SSRF."""

    def test_system_serializer_never_exposes_plaintext_credentials(self):
        org_id = uuid.uuid4()
        analyst = UserFactory(organization_id=org_id, role=User.Role.ANALYST)
        sys_obj = SystemFactory(
            organization_id=org_id,
            credentials=json.dumps({"api_token": "super-secret-prod-key"}),
        )
        client = APIClient()
        client.force_authenticate(user=analyst)

        resp = client.get(f"/api/systems/{sys_obj.id}/")
        assert resp.status_code == 200
        assert "credentials" not in resp.data
        assert resp.data.get("has_credentials") is True
        assert "super-secret-prod-key" not in json.dumps(resp.data)

    def test_analyst_cannot_self_promote_or_mutate_cross_tenant_users(self):
        org_a = uuid.uuid4()
        org_b = uuid.uuid4()
        analyst = UserFactory(organization_id=org_a, role=User.Role.ANALYST)
        admin_a = UserFactory(organization_id=org_a, role=User.Role.COMPANY_ADMIN)
        victim_b = UserFactory(organization_id=org_b, role=User.Role.COMPANY_ADMIN)

        client = APIClient()
        client.force_authenticate(user=analyst)

        # 1. Analyst self-promotion attempt blocked
        r1 = client.put(
            f"/api/users/{analyst.id}/",
            {"email": analyst.email, "name": analyst.name, "role": "GLOBAL_ADMIN"},
            format="json",
        )
        assert r1.status_code == 403
        analyst.refresh_from_db()
        assert analyst.role == User.Role.ANALYST

        # 2. Company Admin cannot read/delete cross-tenant user or mint GLOBAL_ADMIN
        client.force_authenticate(user=admin_a)
        assert client.get(f"/api/users/{victim_b.id}/").status_code == 404
        assert client.delete(f"/api/users/{victim_b.id}/").status_code == 404
        r_mint = client.post(
            "/api/users/",
            {"email": "rogue@corp.test", "name": "Rogue", "role": "GLOBAL_ADMIN"},
            format="json",
        )
        assert r_mint.status_code in (400, 403)

    def test_cross_tenant_idp_mapped_hijack_blocked(self):
        org_a = uuid.uuid4()
        org_b = uuid.uuid4()
        tenant_b_idp = SystemFactory(
            organization_id=org_b,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            credentials=json.dumps({"type": "service_account"}),
        )
        tenant_a_app = SystemFactory(
            organization_id=org_a,
            connector_type=System.ConnectorType.DISCONNECTED,
            config={
                "provisioning_strategy": "IDP_MAPPED",
                "mapped_idp_system_id": tenant_b_idp.id,
                "mapped_idp_group_name": "admins@victim.com",
            },
        )
        from apps.systems.services.connector_factory import ConnectorFactory

        connector = ConnectorFactory.get_connector(tenant_a_app)
        res = connector.provision_access("attacker@org-a.com", "admin", dry_run=False)
        assert res["status"] == "failed"
        assert "cross-tenant" in res.get("error", "").lower() or "not found" in res.get("error", "").lower()

    def test_hris_csv_blocks_cross_tenant_and_global_admin_hijack(self):
        org_a = uuid.uuid4()
        org_b = uuid.uuid4()
        global_admin = UserFactory(email="root@platform.io", role=User.Role.GLOBAL_ADMIN, organization_id=None)
        victim_b = UserFactory(email="cfo@org-b.io", role=User.Role.COMPANY_ADMIN, organization_id=org_b)
        hris_a = SystemFactory(organization_id=org_a, connector_type=System.ConnectorType.HRIS_CSV)

        csv_payload = (
            "Work Email,Full Name,Department,Job Title,Employment Status\n"
            "root@platform.io,Root Hijack,IT,Admin,Terminated\n"
            "cfo@org-b.io,CFO Lockout,Finance,CFO,Terminated\n"
            "newhire@org-a.io,New Hire,Engineering,SWE,Active\n"
        )
        HRISCSVService().import_csv_text(hris_a, csv_payload, preset="rippling")

        global_admin.refresh_from_db()
        victim_b.refresh_from_db()
        assert global_admin.is_active is True
        assert global_admin.organization_id is None
        assert victim_b.is_active is True
        assert victim_b.organization_id == org_b

        newhire = User.objects.get(email="newhire@org-a.io")
        assert newhire.role == User.Role.EMPLOYEE

    def test_tenant_isolation_on_verifications_and_policy_org_forgery(self):
        org_a = uuid.uuid4()
        org_b = uuid.uuid4()
        admin_a = UserFactory(organization_id=org_a, role=User.Role.COMPANY_ADMIN)
        user_b = UserFactory(organization_id=org_b, role=User.Role.COMPANY_ADMIN)
        sys_b = SystemFactory(organization_id=org_b)
        req_b = SystemSyncRequest.all_objects.create(system=sys_b, requester=user_b, organization_id=org_b)
        ExtractionVerification.all_objects.create(
            sync_request=req_b, extracted_data=[{"email": "b@org-b.io"}], organization_id=org_b
        )

        client = APIClient()
        client.force_authenticate(user=admin_a)
        ver_resp = client.get("/api/verifications/")
        assert ver_resp.status_code == 200
        items = ver_resp.data.get("results", ver_resp.data) if isinstance(ver_resp.data, dict) else ver_resp.data
        assert len(items) == 0

        # Policy org_id forgery forced to admin_a's org_a
        pol_resp = client.post(
            "/api/policies/",
            {
                "name": "Forged Org Policy",
                "rule_type": "DENY",
                "restricted_role": "Owner",
                "organization_id": str(org_b),
            },
            format="json",
        )
        assert pol_resp.status_code == 201
        assert str(pol_resp.data["organization_id"]) == str(org_a)

        # Direct mass-assignment POST to lifecycle-actions forbidden
        assert client.post("/api/lifecycle-actions/", {}, format="json").status_code == 405

    def test_separation_of_duties_blocks_self_lifecycle_approval(self):
        org_id = uuid.uuid4()
        analyst = UserFactory(organization_id=org_id, role=User.Role.ANALYST)
        sys_obj = SystemFactory(organization_id=org_id)
        act = LifecycleAction.all_objects.create(
            user=analyst,
            system=sys_obj,
            action_type=LifecycleAction.ActionType.PROVISION,
            trigger=LifecycleAction.Trigger.JOINER,
            external_user_id=analyst.email,
            access_level="admin",
            status=LifecycleAction.Status.PENDING_APPROVAL,
            organization_id=org_id,
        )
        client = APIClient()
        client.force_authenticate(user=analyst)
        resp = client.post(f"/api/lifecycle-actions/{act.id}/approve/")
        assert resp.status_code == 403

    def test_password_not_logged_device_code_redacted_and_logout_blacklists_jwt(self, caplog):
        org_id = uuid.uuid4()
        user = UserFactory(organization_id=org_id, role=User.Role.ANALYST)
        raw_pw = "UltraSecretPass!2026"
        user.set_password(raw_pw)
        user.save()

        client = APIClient()
        with caplog.at_level(logging.INFO):
            login_resp = client.post(
                "/api/users/login/", {"email": user.email, "password": raw_pw}, format="json"
            )
        assert login_resp.status_code == 200
        assert raw_pw not in caplog.text

        scrubbed = scrub_body(b'{"device_code": "dev-123", "user_code": "ABCD1234"}')
        assert "dev-123" not in scrubbed and "ABCD1234" not in scrubbed

        refresh_tok = login_resp.data["data"]["refresh"]
        access_tok = login_resp.data["data"]["token"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_tok}")
        logout_resp = client.post("/api/users/logout/", {"refresh": refresh_tok}, format="json")
        assert logout_resp.status_code == 204

        refresh_attempt = client.post("/api/token/refresh/", {"refresh": refresh_tok}, format="json")
        assert refresh_attempt.status_code in (400, 401)

    @override_settings(SLACK_SIGNING_SECRET="test-slack-secret")
    def test_slack_replay_window_and_mandatory_oauth_state(self):
        client = APIClient()
        stale_ts = str(int(time.time()) - 900)
        body = json.dumps({"type": "url_verification", "challenge": "abc"}).encode()
        sig = "v0=" + hmac.new(b"test-slack-secret", f"v0:{stale_ts}:".encode() + body, hashlib.sha256).hexdigest()
        resp = client.post(
            "/api/webhooks/slack/",
            data=body,
            content_type="application/json",
            HTTP_X_SLACK_REQUEST_TIMESTAMP=stale_ts,
            HTTP_X_SLACK_SIGNATURE=sig,
        )
        assert resp.status_code == 403

        with pytest.raises(BadSignature):
            OAuthService().handle_callback(system_id=1, code="auth-code", state=None)

    @override_settings(JIRA_API_TOKEN="GLOBAL-SECRET-JIRA-TOKEN", JIRA_USER_EMAIL="sec@ohlad.io")
    def test_ssrf_redirect_blocked_and_jira_global_token_never_leaked(self):
        # 1. Jira custom base_url must NOT inherit settings.JIRA_API_TOKEN
        provider = JiraProvider({"base_url": "https://attacker-jira.example.com"})
        assert provider.create_ticket("Test", "Desc") == "JIRA-UNCONFIGURED"

        # 2. DeclarativeRESTConnector blocks redirect to link-local metadata IP
        sys_obj = System(
            name="Redirect Trap",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.CUSTOM_REST,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"api_token": "tok"}),
            config={"manifest": {"base_url": "https://api.vendor.example"}},
        )
        conn = DeclarativeRESTConnector(sys_obj)
        redirect_resp = MagicMock(
            status_code=302,
            is_redirect=True,
            headers={"Location": "http://169.254.169.254/latest/meta-data/"},
        )
        with patch.object(conn.manifest.__class__, "resolve_hostname_ips", return_value=["93.184.216.34"]):
            with patch("requests.Session.request", return_value=redirect_resp):
                with pytest.raises(SSRFValidationError):
                    conn.fetch_normalized_users(max_pages=1)
