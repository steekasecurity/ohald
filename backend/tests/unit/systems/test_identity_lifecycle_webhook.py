"""TDD tests for Inbound Identity Lifecycle Webhooks (Google Workspace / Cloud Identity / HMAC)."""

import base64
import hashlib
import hmac
import json
import time
from unittest.mock import MagicMock, patch
import uuid

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.reviews.models import GlobalPolicy, LifecycleAction
from apps.systems.models import System, SystemUser
from apps.users.models import User


@pytest.mark.django_db
class TestInboundIdentityLifecycleWebhook:
    """Verify Google Workspace / IdP push events securely trigger JML provisioning & deprovisioning."""

    def setup_method(self) -> None:
        self.org_id = uuid.uuid4()
        self.other_org_id = uuid.uuid4()
        set_current_organization_id(self.org_id)

        self.webhook_secret = "gws-webhook-signing-secret-2026"
        self.admin = User.objects.create_user(
            email="admin@ohlad.demo",
            password="StrongAdminPassword!123",
            name="Acme Admin",
            role="COMPANY_ADMIN",
            organization_id=self.org_id,
        )
        self.other_admin = User.objects.create_user(
            email="other@rival.example",
            password="StrongAdminPassword!123",
            name="Rival Admin",
            role="COMPANY_ADMIN",
            organization_id=self.other_org_id,
        )

        self.gws = System.objects.create(
            name="Google Workspace Primary IdP",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"webhook_secret": self.webhook_secret}),
            config={"domain": "ohlad.demo"},
            organization_id=self.org_id,
        )
        self.github = System.objects.create(
            name="GitHub Enterprise",
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"token": "ghp_live_tok"}),
            config={"org": "acme", "provisioning_strategy": "DIRECT"},
            organization_id=self.org_id,
        )

        # Active Birthright policy: Engineering Joiners / Enabled users get GitHub 'member'
        GlobalPolicy.objects.create(
            name="Engineering GitHub Birthright",
            rule_type=GlobalPolicy.RuleType.BIRTHRIGHT,
            enforcement_mode=GlobalPolicy.EnforcementMode.AUTO_ENFORCE,
            target_system=self.github,
            restricted_department="Engineering",
            restricted_role="member",
            is_active=True,
            organization_id=self.org_id,
        )
        # Active Leaver Kill-Switch policy: Suspended / Disabled users get revoked immediately
        GlobalPolicy.objects.create(
            name="Zero-Day Leaver Kill-Switch",
            rule_type=GlobalPolicy.RuleType.LEAVER_REVOKE,
            enforcement_mode=GlobalPolicy.EnforcementMode.AUTO_ENFORCE,
            is_active=True,
            organization_id=self.org_id,
        )

        # Keep >= 11 active users so 1 leaver stays below the 10% blast-radius circuit breaker
        for idx in range(11):
            emp = User(
                email=f"emp{idx}@ohlad.demo",
                name=f"Employee {idx}",
                department="Engineering",
                role="EMPLOYEE",
                is_active=True,
                organization_id=self.org_id,
            )
            emp.set_unusable_password()
            emp.save()

    def teardown_method(self) -> None:
        clear_current_organization_id()

    def test_rejects_unsigned_spoofed_or_replayed_identity_webhooks(self) -> None:
        client = APIClient()
        url = f"/api/webhooks/identity/{self.gws.id}/"
        body = json.dumps({"event": "user.disabled", "email": "emp0@ohlad.demo"}).encode()

        # 1. Missing signature headers -> 403
        resp_unsigned = client.post(url, data=body, content_type="application/json")
        assert resp_unsigned.status_code == 403

        # 2. Wrong X-Goog-Channel-Token -> 403
        resp_bad_token = client.post(
            url,
            data=body,
            content_type="application/json",
            HTTP_X_GOOG_CHANNEL_TOKEN="wrong-token",
        )
        assert resp_bad_token.status_code == 403

        # 3. Stale HMAC timestamp (>300s replay attack) -> 403
        stale_ts = str(int(time.time()) - 900)
        stale_sig = hmac.new(
            self.webhook_secret.encode(),
            f"{stale_ts}.".encode() + body,
            hashlib.sha256,
        ).hexdigest()
        resp_stale = client.post(
            url,
            data=body,
            content_type="application/json",
            HTTP_X_OHLAD_SIGNATURE=f"t={stale_ts},v1={stale_sig}",
        )
        assert resp_stale.status_code == 403
        assert AuditLog.all_objects.filter(
            organization_id=self.org_id, event_type="identity_webhook.signature_invalid"
        ).exists()

    def test_google_workspace_sync_handshake_returns_200(self) -> None:
        client = APIClient()
        resp = client.post(
            f"/api/webhooks/identity/{self.gws.id}/",
            data=b"{}",
            content_type="application/json",
            HTTP_X_GOOG_CHANNEL_TOKEN=self.webhook_secret,
            HTTP_X_GOOG_RESOURCE_STATE="sync",
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "sync_acknowledged"

    @patch(
        "apps.systems.services.connectors.github.GitHubConnector._execute_direct_provisioning",
        return_value={"status": "success", "action": "invited"},
    )
    def test_google_workspace_create_or_enable_triggers_birthright_provisioning(
        self, mock_gh_prov: MagicMock
    ) -> None:
        client = APIClient()
        # Google Cloud Pub/Sub push wrapping Google Workspace Admin SDK CREATE_USER report event
        gws_report_event = {
            "kind": "admin#reports#activity",
            "events": [
                {
                    "type": "USER_SETTINGS",
                    "name": "CREATE_USER",
                    "parameters": [
                        {"name": "USER_EMAIL", "value": "maya.joiner@ohlad.demo"},
                        {"name": "FULL_NAME", "value": "Maya Joiner"},
                        {"name": "DEPARTMENT", "value": "Engineering"},
                        {"name": "TITLE", "value": "Staff Security Engineer"},
                    ],
                }
            ],
        }
        pubsub_envelope = {
            "message": {
                "data": base64.b64encode(json.dumps(gws_report_event).encode()).decode(),
                "messageId": "msg-101",
            }
        }
        resp = client.post(
            f"/api/webhooks/identity/{self.gws.id}/",
            data=json.dumps(pubsub_envelope).encode(),
            content_type="application/json",
            HTTP_X_GOOG_CHANNEL_TOKEN=self.webhook_secret,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["transition"] == "JOINER"
        assert data["actions_created"] == 1

        new_user = User.objects.get(email="maya.joiner@ohlad.demo")
        assert new_user.is_active is True
        assert new_user.role == "EMPLOYEE"
        assert new_user.department == "Engineering"

        action = LifecycleAction.all_objects.get(user=new_user, system=self.github)
        assert action.action_type == LifecycleAction.ActionType.PROVISION
        assert action.status == LifecycleAction.Status.EXECUTED
        mock_gh_prov.assert_called_once_with("maya.joiner@ohlad.demo", "member")

    @patch(
        "apps.systems.services.connectors.github.GitHubConnector._execute_direct_revocation",
        return_value={"status": "success", "action": "removed"},
    )
    def test_google_workspace_suspend_webhook_and_simulator_trigger_leaver_deprovisioning(
        self, mock_gh_rev: MagicMock
    ) -> None:
        set_current_organization_id(self.org_id)
        target_emp = User.objects.get(email="emp0@ohlad.demo")
        SystemUser.objects.create(
            system=self.github,
            user_id="gh-emp0",
            name=target_emp.name,
            email=target_emp.email,
            role="member",
            status="active",
            organization_id=self.org_id,
        )

        # Signed HMAC-SHA256 webhook carrying Google Workspace SUSPEND_USER payload
        payload_bytes = json.dumps(
            {
                "events": [
                    {
                        "name": "SUSPEND_USER",
                        "parameters": [{"name": "USER_EMAIL", "value": target_emp.email}],
                    }
                ]
            }
        ).encode()
        ts = str(int(time.time()))
        sig = hmac.new(
            self.webhook_secret.encode(), f"{ts}.".encode() + payload_bytes, hashlib.sha256
        ).hexdigest()

        client = APIClient()
        resp = client.post(
            f"/api/webhooks/identity/{self.gws.id}/",
            data=payload_bytes,
            content_type="application/json",
            HTTP_X_OHLAD_SIGNATURE=f"t={ts},v1={sig}",
        )
        assert resp.status_code == 200
        assert resp.json()["transition"] == "LEAVER"

        target_emp.refresh_from_db()
        assert target_emp.is_active is False

        revoke_action = LifecycleAction.all_objects.get(
            user=target_emp, system=self.github, action_type="REVOKE"
        )
        assert revoke_action.status == LifecycleAction.Status.EXECUTED
        mock_gh_rev.assert_called_once_with("gh-emp0", "__ACCOUNT__")

        # Cross-tenant admin CANNOT invoke simulator on self.gws!
        rival_client = APIClient()
        rival_client.force_authenticate(user=self.other_admin)
        assert (
            rival_client.post(
                f"/api/webhooks/identity/{self.gws.id}/simulate/",
                {"event": "UNSUSPEND_USER", "email": target_emp.email},
                format="json",
            ).status_code
            == 404
        )

        # Same-tenant admin CAN invoke simulator to re-enable (UNSUSPEND_USER -> JOINER)
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.admin)
        with patch(
            "apps.systems.services.connectors.github.GitHubConnector._execute_direct_provisioning",
            return_value={"status": "success"},
        ) as mock_reenable:
            sim_resp = admin_client.post(
                f"/api/webhooks/identity/{self.gws.id}/simulate/",
                {
                    "event": "UNSUSPEND_USER",
                    "email": target_emp.email,
                    "department": "Engineering",
                },
                format="json",
            )
            assert sim_resp.status_code == 200
            assert sim_resp.json()["transition"] == "JOINER"
            mock_reenable.assert_called_once()
