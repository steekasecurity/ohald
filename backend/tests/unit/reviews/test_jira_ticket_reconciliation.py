"""Unit tests for closed-loop Atlassian Jira ticket remediation tracking ('Trust, then Verify')."""

import hashlib
import hmac
import json
import uuid

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog, DriftAlert
from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.core.models import Organization
from apps.reviews.models import Campaign, LifecycleAction, Recommendation
from apps.reviews.services.remediation.ticket_tracker import TicketRemediationTracker
from apps.systems.models import System, SystemUser
from apps.users.models import User


@pytest.mark.django_db
class TestJiraTicketReconciliation:
    """Verify closed-loop Jira ticket status tracking, post-ticket sync verification, and webhook HMAC."""

    def setup_method(self):
        self.org_id = uuid.uuid4()
        self.org = Organization.objects.create(id=self.org_id, name="Atlassian Remediation Org")
        set_current_organization_id(self.org_id)

        self.analyst = User.objects.create_user(
            email="analyst@corp.example",
            password="StrongPassword123!",
            name="IAM Analyst",
            role=User.Role.COMPANY_ADMIN,
            organization_id=self.org_id,
        )
        self.jira = System.objects.create(
            name="Jira Cloud ITSM",
            organization_id=self.org_id,
            type=System.SystemType.TICKETING,
            connector_type=System.ConnectorType.JIRA,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps(
                {
                    "base_url": "https://corp.atlassian.net",
                    "user_email": "bot@corp.example",
                    "api_token": "jira-secret-token",
                    "webhook_secret": "jira-wh-hmac-secret",
                }
            ),
            config={"project_key": "IAM"},
        )
        self.target_sys = System.objects.create(
            name="Amplitude Prod",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.AMPLITUDE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"api_key": "amp-key"}),
        )

    def teardown_method(self):
        clear_current_organization_id()

    def test_reconcile_tickets_verifies_removal_marks_reconciled_and_comments_jira(self, mocker):
        emp = User.objects.create_user(
            email="leaver@corp.example",
            password="StrongPassword123!",
            name="Leaver",
            role=User.Role.EMPLOYEE,
            organization_id=self.org_id,
            is_active=False,
        )
        su = SystemUser.objects.create(
            system=self.target_sys,
            organization_id=self.org_id,
            user_id="amp-leaver",
            name="Leaver",
            email="leaver@corp.example",
            status="active",
        )
        action = LifecycleAction.objects.create(
            organization_id=self.org_id,
            user=emp,
            system=self.target_sys,
            action_type=LifecycleAction.ActionType.REVOKE,
            trigger=LifecycleAction.Trigger.LEAVER,
            external_user_id="leaver@corp.example",
            access_level="__ACCOUNT__",
            status=LifecycleAction.Status.ESCALATED_TO_JIRA,
            dry_run=False,
            ticket_id="IAM-101",
        )

        campaign = Campaign.objects.create(
            name="Q4 Orphan Review",
            organization_id=self.org_id,
            status=Campaign.CampaignStatus.ACTIVE,
        )
        campaign.target_systems.add(self.target_sys)
        orphan_rec = Recommendation.objects.create(
            campaign=campaign,
            organization_id=self.org_id,
            user=None,
            user_email="orphan@external.io",
            user_id_external="amp-orphan-9",
            access_level="Admin",
            ai_action=Recommendation.AIAction.REVOKE,
            ai_citation="Orphan account",
            status=Recommendation.RecommendationStatus.APPROVED_MANUAL,
            remediation_ticket_id="IAM-102",
            matching_evidence={"system_id": self.target_sys.id, "system_name": self.target_sys.name},
        )

        # Simulate IT admin actually removing `leaver@corp.example` during fresh sync!
        def fake_sync(sys_id):
            su.status = "inactive"
            su.save(update_fields=["status"])

        mocker.patch("apps.systems.services.sync_service.SyncService.sync_system", side_effect=fake_sync)
        mocker.patch(
            "apps.reviews.services.remediation.providers.jira.JiraProvider.get_ticket_status",
            return_value="Done",
        )
        comment_spy = mocker.patch(
            "apps.reviews.services.remediation.providers.jira.JiraProvider.add_comment",
            return_value=True,
        )

        summary = TicketRemediationTracker().reconcile_organization_tickets(self.org_id)
        assert summary["lifecycle_reconciled"] == 1
        assert summary["recommendations_verified"] == 1

        action.refresh_from_db()
        orphan_rec.refresh_from_db()
        assert action.status == LifecycleAction.Status.RECONCILED
        assert orphan_rec.remediation_verified is True
        assert orphan_rec.status == Recommendation.RecommendationStatus.DEPROVISIONED
        assert comment_spy.call_count == 2
        assert AuditLog.all_objects.filter(
            organization_id=self.org_id, event_type="remediation.ticket_verified"
        ).count() == 2

    def test_reconcile_tickets_raises_drift_alert_when_jira_done_but_access_still_active(self, mocker):
        emp = User.objects.create_user(
            email="still-active@corp.example",
            password="StrongPassword123!",
            name="Still Active",
            role=User.Role.EMPLOYEE,
            organization_id=self.org_id,
            is_active=False,
        )
        SystemUser.objects.create(
            system=self.target_sys,
            organization_id=self.org_id,
            user_id="amp-still-active",
            name="Still Active",
            email="still-active@corp.example",
            status="active",
        )
        action = LifecycleAction.objects.create(
            organization_id=self.org_id,
            user=emp,
            system=self.target_sys,
            action_type=LifecycleAction.ActionType.REVOKE,
            trigger=LifecycleAction.Trigger.LEAVER,
            external_user_id="still-active@corp.example",
            access_level="__ACCOUNT__",
            status=LifecycleAction.Status.ESCALATED_TO_JIRA,
            dry_run=False,
            ticket_id="IAM-202",
        )

        # Sync runs, but IT forgot to actually deactivate the account in Amplitude!
        mocker.patch("apps.systems.services.sync_service.SyncService.sync_system", return_value=None)
        mocker.patch(
            "apps.reviews.services.remediation.providers.jira.JiraProvider.get_ticket_status",
            return_value="Done",
        )
        comment_spy = mocker.patch(
            "apps.reviews.services.remediation.providers.jira.JiraProvider.add_comment",
            return_value=True,
        )

        summary = TicketRemediationTracker().reconcile_organization_tickets(self.org_id)
        assert summary["lifecycle_reconciled"] == 0
        assert summary["verification_failures"] == 1

        action.refresh_from_db()
        assert action.status == LifecycleAction.Status.ESCALATED_TO_JIRA
        assert DriftAlert.all_objects.filter(
            organization_id=self.org_id,
            system=self.target_sys,
            user_email="still-active@corp.example",
        ).exists()
        assert comment_spy.called

    def test_jira_webhook_verifies_hmac_and_on_demand_api_reconciles(self, mocker):
        emp = User.objects.create_user(
            email="wh-leaver@corp.example",
            password="StrongPassword123!",
            name="Webhook Leaver",
            role=User.Role.EMPLOYEE,
            organization_id=self.org_id,
            is_active=False,
        )
        action = LifecycleAction.objects.create(
            organization_id=self.org_id,
            user=emp,
            system=self.target_sys,
            action_type=LifecycleAction.ActionType.REVOKE,
            trigger=LifecycleAction.Trigger.LEAVER,
            external_user_id="wh-leaver@corp.example",
            access_level="__ACCOUNT__",
            status=LifecycleAction.Status.ESCALATED_TO_JIRA,
            dry_run=False,
            ticket_id="IAM-303",
        )

        mocker.patch("apps.systems.services.sync_service.SyncService.sync_system", return_value=None)
        mocker.patch(
            "apps.reviews.services.remediation.providers.jira.JiraProvider.add_comment",
            return_value=True,
        )

        client = APIClient()
        url = f"/api/webhooks/jira/{self.jira.id}/"
        payload = {
            "webhookEvent": "jira:issue_updated",
            "issue": {"key": "IAM-303", "fields": {"status": {"name": "Resolved"}}},
        }
        raw = json.dumps(payload).encode("utf-8")

        # 1. Unsigned request rejected 401
        bad = client.post(url, data=raw, content_type="application/json")
        assert bad.status_code == 401

        # 2. Signed Atlassian X-Hub-Signature (sha256=<hex>) reconciles immediately!
        sig = "sha256=" + hmac.new(b"jira-wh-hmac-secret", raw, hashlib.sha256).hexdigest()
        ok = client.post(
            url,
            data=raw,
            content_type="application/json",
            HTTP_X_HUB_SIGNATURE=sig,
        )
        assert ok.status_code == 200
        action.refresh_from_db()
        assert action.status == LifecycleAction.Status.RECONCILED

        # 3. Authenticated Analyst API endpoint `/api/lifecycle-actions/reconcile_tickets/`
        client.force_authenticate(user=self.analyst)
        api_resp = client.post("/api/lifecycle-actions/reconcile_tickets/")
        assert api_resp.status_code == 200
        assert "lifecycle_reconciled" in api_resp.json()
