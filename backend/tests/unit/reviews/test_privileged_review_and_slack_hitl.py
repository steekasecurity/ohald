"""TDD suite for Privileged Access Reviews, Slack Disconnected HITL, SSRF, and SoD hardening."""

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings
from rest_framework.test import APIClient

from apps.core.context import clear_current_organization_id, set_current_organization_id
from apps.core.models import Organization
from apps.core.utils.http_safety import SafeHTTPSession
from apps.reviews.models import Campaign, PendingDeprovisioning, Recommendation
from apps.reviews.services.deprovisioning.service import DeprovisioningService
from apps.reviews.services.remediation.orchestrator import RemediationOrchestrator
from apps.reviews.services.review_service import ReviewService
from apps.systems.models import ExtractionVerification, System, SystemSyncRequest, SystemUser
from apps.systems.services.connectors.manifest import SSRFValidationError
from apps.systems.services.sync_service import SyncService, SystemSyncService
from apps.users.models import User


@pytest.mark.django_db
class TestPrivilegedReviewAndSlackWorkflow:
    """Validate Privileged Access Review scoping, Slack HITL evidence flow, and security gates."""

    def setup_method(self):
        self.org_id = uuid.uuid4()
        self.org = Organization.objects.create(id=self.org_id, name="Steeka Test Org")
        set_current_organization_id(self.org_id)

        self.admin = User.objects.create_user(
            email="admin@steekasecurity.test",
            password="Password!123",
            name="Admin User",
            organization_id=self.org_id,
            role=User.Role.COMPANY_ADMIN,
        )
        self.analyst = User.objects.create_user(
            email="analyst@steekasecurity.test",
            password="Password!123",
            name="Analyst User",
            organization_id=self.org_id,
            role=User.Role.ANALYST,
        )
        self.employee = User.objects.create_user(
            email="rep@steekasecurity.test",
            password="Password!123",
            name="Sales Rep",
            organization_id=self.org_id,
            role=User.Role.EMPLOYEE,
        )

        self.hris = System.objects.create(
            name="Rippling HRIS",
            organization_id=self.org_id,
            type=System.SystemType.HRIS,
            connector_type=System.ConnectorType.HRIS_CSV,
            is_system_of_truth=True,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"preset": "rippling"}),
        )
        for email, name, dept in [
            ("admin.eng@steekasecurity.test", "Eng Admin", "Engineering"),
            ("standard.user@steekasecurity.test", "Standard User", "Sales"),
        ]:
            SystemUser.objects.create(
                system=self.hris,
                organization_id=self.org_id,
                user_id=email,
                name=name,
                email=email,
                department=dept,
                status="active",
            )

    def teardown_method(self):
        clear_current_organization_id()

    @override_settings(AI_PROVIDER="none")
    def test_privileged_only_campaign_filters_to_privileged_and_blocks_rubber_stamp(self):
        """PRIVILEGED_ONLY campaigns only review admin/NHI accounts and block batch rubber-stamping."""
        github = System.objects.create(
            name="GitHub Org",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GITHUB,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"access_token": "tok", "org": "steeka"}),
        )
        SystemUser.objects.create(
            system=github,
            organization_id=self.org_id,
            user_id="gh-admin",
            name="Eng Admin",
            email="admin.eng@steekasecurity.test",
            role="Organization Owner",
            status="active",
        )
        SystemUser.objects.create(
            system=github,
            organization_id=self.org_id,
            user_id="gh-member",
            name="Standard User",
            email="standard.user@steekasecurity.test",
            role="member",
            status="active",
        )
        SystemUser.objects.create(
            system=github,
            organization_id=self.org_id,
            user_id="gh-bot",
            name="CI Deploy Bot",
            email="ci-bot@steekasecurity.test",
            role="member",
            user_type="SERVICE_ACCOUNT",
            status="active",
        )

        with patch.object(SyncService, "sync_system", return_value=None):
            campaign = ReviewService().start_review(
                name="Weekly Privileged Admin Review",
                system_ids=[github.id],
                requester=self.admin,
                review_scope=Campaign.ReviewScope.PRIVILEGED_ONLY,
            )

        assert campaign.review_scope == Campaign.ReviewScope.PRIVILEGED_ONLY
        recs = list(Recommendation.objects.filter(campaign=campaign))
        emails = {r.user_email for r in recs}
        assert "admin.eng@steekasecurity.test" in emails
        assert "ci-bot@steekasecurity.test" in emails
        assert "standard.user@steekasecurity.test" not in emails
        assert all(r.is_privileged for r in recs)

        # Privileged APPROVE findings must NOT be silently batch-approved without individual review
        admin_rec = Recommendation.objects.get(
            campaign=campaign, user_email="admin.eng@steekasecurity.test"
        )
        admin_rec.ai_action = Recommendation.AIAction.APPROVE
        admin_rec.status = Recommendation.RecommendationStatus.PENDING
        admin_rec.save()

        summary = ReviewService().batch_approve_verified(campaign.id, self.admin)
        assert summary["approved_count"] == 0
        admin_rec.refresh_from_db()
        assert admin_rec.status == Recommendation.RecommendationStatus.PENDING

    @override_settings(AI_PROVIDER="none")
    def test_disconnected_slack_plain_text_and_confirm_evaluates_active_campaign(self):
        """Plain-text Slack replies parse without backticks and approval evaluates open campaigns."""
        legacy = System.objects.create(
            name="Legacy Billing Portal",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.DISCONNECTED,
            status=System.SystemStatus.ACTIVE,
            system_owner_slack_id="C0LEGACY",
        )

        with patch("apps.systems.services.slack_service.SlackService.send_message") as mock_send:
            mock_send.return_value = {"ts": "1700000001.000100"}
            campaign = ReviewService().start_review(
                name="Q4 Disconnected Audit",
                system_ids=[legacy.id],
                requester=self.admin,
            )

            sync_req = SystemSyncRequest.objects.get(system=legacy)
            assert sync_req.organization_id == self.org_id

            # Owner replies in plain text WITHOUT markdown code fences
            plain_reply = (
                "Here are the current users:\n"
                "Eng Admin <admin.eng@steekasecurity.test> - Billing Admin\n"
                "Former Contractor <ex.contractor@external.io> - Viewer"
            )
            SystemSyncService().process_slack_submission([], plain_reply, sync_req.thread_ts)

            verif = ExtractionVerification.objects.get(sync_request=sync_req)
            assert verif.organization_id == self.org_id
            assert len(verif.extracted_data) == 2

            # Analyst approves verification -> SystemUsers saved AND open campaign evaluated!
            SystemSyncService().confirm_verification(verif.id, self.analyst)

        recs = list(Recommendation.objects.filter(campaign=campaign, system=legacy))
        assert len(recs) == 2
        orphan_rec = next(r for r in recs if r.user_email == "ex.contractor@external.io")
        assert orphan_rec.ai_action == Recommendation.AIAction.REVOKE

    def test_connector_registry_includes_claude_heymarket_and_chilipiper(self):
        """All 3 newer SaaS/AI connectors are wired in CONNECTOR_REGISTRY for SyncService."""
        from apps.systems.services.connectors.registry import CONNECTOR_REGISTRY

        assert "claude" in CONNECTOR_REGISTRY
        assert "heymarket" in CONNECTOR_REGISTRY
        assert "chilipiper" in CONNECTOR_REGISTRY

    def test_safe_http_session_request_blocks_loopback_redirect_ssrf(self):
        """Calling SafeHTTPSession.get/request directly still enforces SSRF redirect checks."""
        session = SafeHTTPSession()
        redirect_resp = MagicMock()
        redirect_resp.status_code = 302
        redirect_resp.headers = {"Location": "http://169.254.169.254/latest/meta-data/"}

        with (
            patch(
                "apps.systems.services.connectors.manifest.ConnectorManifest.validate_safe_url",
                side_effect=["https://api.example.com/v1/users", SSRFValidationError("Blocked")],
            ),
            patch("requests.Session.request", return_value=redirect_resp),
        ):
            with pytest.raises(SSRFValidationError):
                session.get("https://api.example.com/v1/users")

    def test_deprovisioning_passes_account_sentinel_and_skips_approved_exceptions(self):
        """Campaign REVOKE uses '__ACCOUNT__' unless scoped, and approved exceptions skip Jira."""
        gws = System.objects.create(
            name="Google Workspace",
            organization_id=self.org_id,
            type=System.SystemType.SAAS,
            connector_type=System.ConnectorType.GOOGLE_WORKSPACE,
            status=System.SystemStatus.ACTIVE,
            credentials=json.dumps({"domain": "steekasecurity.test"}),
        )
        campaign = Campaign.objects.create(
            name="Revoke Test",
            organization_id=self.org_id,
            status=Campaign.CampaignStatus.ACTIVE,
        )
        campaign.target_systems.add(gws)

        rec_revoke = Recommendation.objects.create(
            campaign=campaign,
            system=gws,
            organization_id=self.org_id,
            user_email="leaver@steekasecurity.test",
            user_id_external="leaver@steekasecurity.test",
            access_level="Super Admin",
            ai_action=Recommendation.AIAction.REVOKE,
            ai_citation="Terminated in HRIS",
            status=Recommendation.RecommendationStatus.PENDING_DEPROVISIONING,
            matching_evidence={"system_id": gws.id, "system_name": gws.name},
        )
        pending = PendingDeprovisioning.objects.create(
            organization_id=self.org_id,
            recommendation=rec_revoke,
            status=PendingDeprovisioning.Status.APPROVED,
            approved_by=self.admin,
        )

        mock_connector = MagicMock()
        mock_connector.revoke_access.return_value = {"status": "success"}
        with patch(
            "apps.systems.services.connector_factory.ConnectorFactory.get_connector",
            return_value=mock_connector,
        ):
            ok = DeprovisioningService().execute_revocation(pending.id)

        assert ok is True
        mock_connector.revoke_access.assert_called_once_with(
            "leaver@steekasecurity.test", "__ACCOUNT__", dry_run=False
        )

        # Approved manual exception should NOT generate mandatory Jira ticket
        Recommendation.objects.create(
            campaign=campaign,
            system=gws,
            organization_id=self.org_id,
            user_email="exception@steekasecurity.test",
            access_level="Admin",
            ai_action=Recommendation.AIAction.REVOKE,
            ai_citation="Exception granted",
            status=Recommendation.RecommendationStatus.APPROVED_MANUAL,
            matching_evidence={"system_id": gws.id, "system_name": gws.name},
        )
        with patch.object(
            RemediationOrchestrator, "_create_remediation_ticket"
        ) as mock_create_ticket:
            RemediationOrchestrator().remediate_campaign(campaign.id)
            mock_create_ticket.assert_not_called()

    def test_recommendation_rbac_blocks_employee_mutation_and_self_approval(self):
        """Employees cannot DELETE/PATCH recommendations and analysts cannot self-approve."""
        campaign = Campaign.objects.create(
            name="RBAC Test",
            organization_id=self.org_id,
            status=Campaign.CampaignStatus.ACTIVE,
        )
        rec = Recommendation.objects.create(
            campaign=campaign,
            organization_id=self.org_id,
            user=self.analyst,
            user_email=self.analyst.email,
            access_level="Admin",
            ai_action=Recommendation.AIAction.REVOKE,
            ai_citation="Review",
            status=Recommendation.RecommendationStatus.PENDING,
        )

        emp_client = APIClient()
        emp_client.force_authenticate(user=self.employee)
        del_resp = emp_client.delete(f"/api/recommendations/{rec.id}/")
        assert del_resp.status_code in (403, 405)

        analyst_client = APIClient()
        analyst_client.force_authenticate(user=self.analyst)
        self_approve = analyst_client.post(f"/api/recommendations/{rec.id}/approve/")
        assert self_approve.status_code == 403

    def test_html_signature_allowlist_sanitizer_neutralizes_svg_and_entity_xss(self):
        """Allowlist HTML parser strips SVG onload, style, and entity-encoded javascript URLs."""
        from apps.systems.services.gws_alias_signature_service import (
            GoogleWorkspaceAliasSignatureService,
        )

        malicious = (
            '<div><strong>{{full_name}}</strong><svg/onload=alert(1)>'
            '<img/src=x/onerror=alert(1)>'
            '<a href="&#106;avascript:alert(1) ">Click</a></div>'
        )
        cleaned = GoogleWorkspaceAliasSignatureService.sanitize_signature_html(malicious)
        assert "onload" not in cleaned.lower()
        assert "onerror" not in cleaned.lower()
        assert "javascript" not in cleaned.lower()
        assert 'href="#"' in cleaned
