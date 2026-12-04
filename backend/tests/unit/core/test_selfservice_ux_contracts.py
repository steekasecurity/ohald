"""TDD tests for Self-Service Analyst & Administrator UX contracts and offline resilience."""

import uuid

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.audit.models import Webhook
from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.core.models import Organization
from apps.reviews.models import Campaign, PendingDeprovisioning, Recommendation
from apps.systems.models import ExtractionVerification, System, SystemSyncRequest, SystemUser
from apps.users.models import User


@pytest.mark.django_db
class TestSelfServiceUXContracts:
    """Verify self-service Admin & Analyst API contracts, offline Slack safety, and RBAC."""

    def setup_method(self):
        self.org_id = uuid.uuid4()
        self.org = Organization.objects.create(
            id=self.org_id,
            name="Self-Service Org",
            slack_notification_channel="C0ALERTS",
            teams_notification_channel="https://teams.example/webhook",
        )
        set_current_organization_id(self.org_id)
        self.company_admin = User.objects.create_user(
            email="admin@selfservice.test",
            password="StrongAdminPass!2026",
            name="Org Admin",
            role=User.Role.COMPANY_ADMIN,
            organization_id=self.org_id,
        )
        self.analyst = User.objects.create_user(
            email="analyst@selfservice.test",
            password="StrongAnalystPass!2026",
            name="Sec Analyst",
            role=User.Role.ANALYST,
            organization_id=self.org_id,
            totp_enabled=True,
            totp_secret="JBSWY3DPEHPK3PXP",
        )

    def teardown_method(self):
        clear_current_organization_id()

    @override_settings(SLACK_BOT_TOKEN="")
    def test_disconnected_manual_evidence_and_verification_succeed_without_slack_token(self):
        """Approving Slack/manual verification and submitting manual evidence work when SLACK_BOT_TOKEN is unset."""
        disc = System.objects.create(
            name="Figma Enterprise (No API)",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.DISCONNECTED,
            status=System.SystemStatus.ACTIVE,
            system_owner_email="design.owner@selfservice.test",
            system_owner_slack_id="C0FIGMA",
        )

        client = APIClient()
        client.force_authenticate(user=self.analyst)

        # 1. Requesting a Slack sync without SLACK_BOT_TOKEN stages a local request instead of crashing
        req_resp = client.post(f"/api/systems/{disc.id}/request_slack_sync/", {}, format="json")
        assert req_resp.status_code == 200
        assert SystemSyncRequest.all_objects.filter(system=disc).exists()

        # 2. Submitting pasted user evidence directly from the UI creates a PENDING verification
        sub_resp = client.post(
            f"/api/systems/{disc.id}/submit_manual_evidence/",
            {
                "text_content": "alice@selfservice.test, Admin\nbob@selfservice.test, Editor\n",
            },
            format="json",
        )
        assert sub_resp.status_code == 201
        verif_id = sub_resp.data["verification_id"]
        verif = ExtractionVerification.all_objects.get(id=verif_id)
        assert verif.status == ExtractionVerification.Status.PENDING
        assert len(verif.extracted_data) == 2

        # 3. Approving the verification succeeds with 200 OK (zero SlackApiError 500!)
        app_resp = client.post(f"/api/verifications/{verif_id}/approve/", {}, format="json")
        assert app_resp.status_code == 200
        assert SystemUser.all_objects.filter(system=disc).count() == 2

    def test_company_admin_can_list_deprovisioning_queue_without_403(self):
        """COMPANY_ADMIN can view GET /api/deprovisioning/ without 403 while STRIDE gate stays enforced on approve."""
        sys_obj = System.objects.create(
            name="GitHub",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
        )
        camp = Campaign.objects.create(name="Test Camp", organization_id=self.org_id)
        rec = Recommendation.objects.create(
            campaign=camp,
            system=sys_obj,
            organization_id=self.org_id,
            user_email="ex@selfservice.test",
            access_level="member",
            ai_action="REVOKE",
        )
        pending = PendingDeprovisioning.objects.create(
            recommendation=rec, organization_id=self.org_id
        )

        client = APIClient()
        client.force_authenticate(user=self.company_admin)
        list_resp = client.get("/api/deprovisioning/")
        assert list_resp.status_code == 200
        assert len(list_resp.data) == 1

        # STRIDE Elevation-of-Privilege invariant preserved: COMPANY_ADMIN cannot approve deprovisioning gate
        approve_resp = client.post(f"/api/deprovisioning/{pending.id}/approve/")
        assert approve_resp.status_code == 403

    def test_self_profile_patch_and_admin_reset_mfa(self):
        """Analyst can PATCH /api/users/me/ (without role escalation), and Admin can reset locked MFA."""
        analyst_client = APIClient()
        analyst_client.force_authenticate(user=self.analyst)

        patch_resp = analyst_client.patch(
            "/api/users/me/",
            {
                "name": "Samira Updated",
                "title": "Principal IAM Analyst",
                "slack_id": "U0999SAM",
                "role": "GLOBAL_ADMIN",  # Must be ignored!
            },
            format="json",
        )
        assert patch_resp.status_code == 200
        self.analyst.refresh_from_db()
        assert self.analyst.name == "Samira Updated"
        assert self.analyst.title == "Principal IAM Analyst"
        assert self.analyst.slack_id == "U0999SAM"
        assert self.analyst.role == User.Role.ANALYST

        # Analyst cannot reset MFA on users
        denied = analyst_client.post(f"/api/users/{self.analyst.id}/reset_mfa/")
        assert denied.status_code == 403

        # Company Admin can reset locked-out Analyst MFA
        admin_client = APIClient()
        admin_client.force_authenticate(user=self.company_admin)
        reset_resp = admin_client.post(f"/api/users/{self.analyst.id}/reset_mfa/")
        assert reset_resp.status_code == 200
        self.analyst.refresh_from_db()
        assert self.analyst.totp_enabled is False
        assert not self.analyst.totp_secret

    def test_webhook_metadata_organization_fields_feature_flags_and_nested_simulator(self):
        """Webhooks persist name/service/is_active, Org exposes Teams/Slack fields, FeatureFlags & Simulator work."""
        client = APIClient()
        client.force_authenticate(user=self.company_admin)

        # 1. Webhook name & service persisted
        wh_resp = client.post(
            "/api/webhooks/",
            {
                "name": "SOC Slack Channel",
                "service": "slack",
                "url": "https://hooks.slack.com/services/T000/B000/XXXX",
                "events": ["campaign.completed", "drift.detected"],
                "is_active": True,
            },
            format="json",
        )
        assert wh_resp.status_code == 201
        wh = Webhook.all_objects.get(id=wh_resp.data["id"])
        assert wh.name == "SOC Slack Channel"
        assert wh.service == "slack"
        assert wh.is_active is True

        # 2. Organization exposes slack & teams channels
        org_resp = client.get(f"/api/organizations/{self.org_id}/")
        assert org_resp.status_code == 200
        assert org_resp.data["slack_notification_channel"] == "C0ALERTS"
        assert org_resp.data["teams_notification_channel"] == "https://teams.example/webhook"

        # 3. FeatureFlags returns full typed camelCase dictionary
        ff_resp = client.get("/api/feature-flags/")
        assert ff_resp.status_code == 200
        flags = ff_resp.data["data"]
        for key in (
            "enableMFA",
            "enableWebhooks",
            "enableCSVExport",
            "enableRealTimeAlerts",
            "enableBulkOperations",
            "enableAuditLog",
            "enableSystemConnectors",
        ):
            assert flags.get(key) is True

        # 4. Identity webhook simulator accepts nested Google Workspace activity envelope too
        gws = System.objects.create(
            name="Google Workspace",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
        )
        sim_resp = client.post(
            f"/api/webhooks/identity/{gws.id}/simulate/",
            {
                "kind": "admin#reports#activity",
                "events": [
                    {
                        "name": "CREATE_USER",
                        "parameters": [
                            {"name": "USER_EMAIL", "value": "newhire@selfservice.test"},
                            {"name": "FULL_NAME", "value": "New Hire"},
                            {"name": "DEPARTMENT", "value": "Engineering"},
                        ],
                    }
                ],
            },
            format="json",
        )
        assert sim_resp.status_code == 200
