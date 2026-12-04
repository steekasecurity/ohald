"""Unit tests for upstream sync deletion pruning, Recommendation.system FK, Beat sweeps, and SafeHTTPSession."""

import json
import uuid
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from django.conf import settings
from django.utils import timezone

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.core.models import Organization
from apps.core.utils.http_safety import SafeHTTPSession
from apps.reviews.models import Campaign, PendingDeprovisioning, Recommendation
from apps.reviews.services.ai_review_service import AiReviewService
from apps.reviews.services.verification_service import VerificationService
from apps.systems.models import System, SystemAccess, SystemUser
from apps.systems.services.connectors.amplitude import AmplitudeConnector
from apps.systems.services.connectors.atlassian import AtlassianConnector
from apps.systems.services.connectors.azure_ad import AzureADConnector
from apps.systems.services.connectors.github import GitHubConnector
from apps.systems.services.connectors.gitlab import GitLabConnector
from apps.systems.services.connectors.gong import GongConnector
from apps.systems.services.connectors.hris_csv import HRISCSVConnector
from apps.systems.services.connectors.zoom import ZoomConnector
from apps.users.models import User


def _json_resp(status_code: int, payload):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = payload
    resp.text = json.dumps(payload)
    resp.headers = {}
    resp.raise_for_status = MagicMock()
    return resp


@pytest.mark.django_db
class TestSyncPruningAndSystemAttribution:
    """Verify full-snapshot deletion pruning, multi-system Recommendation attribution, and sweeps."""

    def setup_method(self):
        self.org_id = uuid.uuid4()
        self.org = Organization.objects.create(id=self.org_id, name="Precision Sync Org")
        set_current_organization_id(self.org_id)

    def teardown_method(self):
        clear_current_organization_id()

    def test_full_snapshot_sync_marks_deleted_upstream_users_inactive_and_spares_hris_csv(
        self, mocker
    ):
        gitlab_sys = System.objects.create(
            name="GitLab Cloud",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITLAB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"private_token": "glpat-test"}),
            config={"group_id": "42"},
        )

        # Snapshot 1: Alice and Bob are both active in GitLab
        snap1_members = [
            {"id": 1, "username": "alice", "name": "Alice", "state": "active", "access_level": 40, "email": "alice@corp.io"},
            {"id": 2, "username": "bob", "name": "Bob", "state": "active", "access_level": 30, "email": "bob@corp.io"},
        ]
        # Snapshot 2: Bob was deleted directly in GitLab UI; only Alice remains
        snap2_members = [
            {"id": 1, "username": "alice", "name": "Alice", "state": "active", "access_level": 40, "email": "alice@corp.io"},
        ]

        call_idx = {"n": 0}

        def fake_req(method, url, headers=None, params=None, timeout=30, **kwargs):
            if url.endswith("/groups/42/members/all"):
                page = (params or {}).get("page", 1)
                if page > 1:
                    return _json_resp(200, [])
                call_idx["n"] += 1
                return _json_resp(200, snap1_members if call_idx["n"] == 1 else snap2_members)
            if url.endswith("/groups/42/subgroups"):
                return _json_resp(200, [])
            raise AssertionError(f"Unexpected URL: {url}")

        mocker.patch("requests.Session.request", side_effect=fake_req)
        connector = GitLabConnector(gitlab_sys)
        connector.sync()

        assert SystemUser.objects.get(system=gitlab_sys, email="bob@corp.io").status == "active"
        assert SystemAccess.objects.filter(user__system=gitlab_sys, user__email="bob@corp.io").count() == 1

        # Second sync after Bob is deleted upstream
        stats2 = connector.sync()
        alice_su = SystemUser.objects.get(system=gitlab_sys, email="alice@corp.io")
        bob_su = SystemUser.objects.get(system=gitlab_sys, email="bob@corp.io")
        assert alice_su.status == "active"
        assert bob_su.status == "inactive"
        assert stats2.get("users_deactivated", 0) == 1
        assert SystemAccess.objects.filter(user=bob_su).count() == 0

        # Push-based HRIS_CSV sync() must NEVER deactivate previously uploaded HRIS rows
        hris_sys = System.objects.create(
            name="Rippling CSV",
            organization_id=self.org_id,
            type=System.SystemType.HRIS,
            connector_type=System.ConnectorType.HRIS_CSV,
            status=System.SystemStatus.ACTIVE,
            is_system_of_truth=True,
            credentials="{}",
        )
        hris_emp = SystemUser.objects.create(
            system=hris_sys,
            organization_id=self.org_id,
            user_id="emp-1",
            name="Alice",
            email="alice@corp.io",
            status="Active",
        )
        HRISCSVConnector(hris_sys).sync()
        hris_emp.refresh_from_db()
        assert hris_emp.status == "Active"

    def test_multi_system_campaign_recommendation_system_fk_and_isolated_verification(
        self, mocker
    ):
        slack_sys = System.objects.create(
            name="Slack Prod",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.SLACK,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"bot_token": "xoxb-1"}),
        )
        aws_sys = System.objects.create(
            name="AWS Prod",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.AWS,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_key_id": "AKIA", "secret_access_key": "sec"}),
        )
        emp = User.objects.create_user(
            email="alice@corp.io",
            password="StrongPassword123!",
            name="Alice",
            role=User.Role.EMPLOYEE,
            organization_id=self.org_id,
        )
        # Alice is active in Slack, and was just removed/deactivated in AWS
        SystemUser.objects.create(
            system=slack_sys,
            organization_id=self.org_id,
            user_id="U111",
            name="Alice",
            email="alice@corp.io",
            status="active",
        )
        aws_su = SystemUser.objects.create(
            system=aws_sys,
            organization_id=self.org_id,
            user_id="arn:aws:iam::123:user/alice",
            name="Alice",
            email="alice@corp.io",
            status="active",
        )

        campaign = Campaign.objects.create(
            name="Q4 Multi-System Campaign",
            organization_id=self.org_id,
            status=Campaign.CampaignStatus.ACTIVE,
        )
        campaign.target_systems.set([slack_sys, aws_sys])

        with pytest.MonkeyPatch.context() as mp:
            mp.setattr(settings, "AI_PROVIDER", "none")
            AiReviewService().conduct_access_review(
                campaign.id,
                aws_sys.id,
                [{"email": "alice@corp.io", "user_id": aws_su.user_id, "role": "Admin"}],
                [{"email": "alice@corp.io", "status": "Terminated"}],
            )

        rec = Recommendation.objects.get(campaign=campaign, user=emp)
        assert rec.system_id == aws_sys.id
        rec.status = Recommendation.RecommendationStatus.APPROVED_MANUAL
        rec.save()

        # Simulate AWS removing Alice while Slack STILL has Alice active!
        def fake_sync(sys_id):
            if sys_id == aws_sys.id:
                aws_su.status = "inactive"
                aws_su.save(update_fields=["status"])

        mocker.patch("apps.systems.services.sync_service.SyncService.sync_system", side_effect=fake_sync)
        VerificationService().verify_campaign_remediation(campaign.id)

        rec.refresh_from_db()
        assert rec.remediation_verified is True

    def test_celery_beat_exception_sweep_and_safe_http_session_parity(self):
        from apps.reviews.tasks import sweep_expired_exception_approvals

        assert "sweep-expired-exception-approvals-every-300s" in settings.CELERY_BEAT_SCHEDULE
        assert "send-pending-sync-reminders-every-3600s" in settings.CELERY_BEAT_SCHEDULE

        sys_obj = System.objects.create(
            name="GitHub Org",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"token": "ghp_1", "access_token": "tok", "api_key": "k", "secret_key": "s"}),
            config={"org": "acme", "cloud_id": "cid", "tenant_id": "tid"},
        )
        for cls in (
            GitHubConnector,
            AzureADConnector,
            AtlassianConnector,
            ZoomConnector,
            GongConnector,
            AmplitudeConnector,
        ):
            inst = cls(sys_obj)
            assert isinstance(inst.session, SafeHTTPSession), f"{cls.__name__} missing SafeHTTPSession"

        emp = User.objects.create_user(
            email="temp@corp.io",
            password="StrongPassword123!",
            name="Temp Exception",
            role=User.Role.EMPLOYEE,
            organization_id=self.org_id,
        )
        campaign = Campaign.objects.create(
            name="Exception Sweep Test",
            organization_id=self.org_id,
            status=Campaign.CampaignStatus.ACTIVE,
        )
        rec = Recommendation.objects.create(
            campaign=campaign,
            system=sys_obj,
            organization_id=self.org_id,
            user=emp,
            user_email=emp.email,
            access_level="Admin",
            ai_action=Recommendation.AIAction.APPROVE,
            ai_citation="Temporary 7-day exception",
            status=Recommendation.RecommendationStatus.APPROVED_MANUAL,
            expires_at=timezone.now() - timedelta(hours=2),
        )

        swept = sweep_expired_exception_approvals()
        assert swept == 1
        rec.refresh_from_db()
        assert rec.status == Recommendation.RecommendationStatus.PENDING_DEPROVISIONING
        assert PendingDeprovisioning.all_objects.filter(recommendation=rec).exists()
